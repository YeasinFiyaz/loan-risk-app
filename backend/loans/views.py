import csv
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST, require_safe

from billing import allowance
from billing.views import paywall_context

from . import scoring
from .forms import WHATIF_FIELDS, AssessmentForm, DecisionForm
from .models import Assessment
from .samples import BOARD, OPEN_ROW, WALKTHROUGH
from .templatetags.money import plain, taka
from .throttle import allowed


def _too_many(request):
    return render(request, 'loans/too_many.html', status=429)


def _result_context(inputs, result):
    """Everything the result page shows besides the headline score."""
    return {
        'result': result,
        'inputs': inputs,
        'purpose_label': scoring.PURPOSE_LABELS[inputs['purpose']],
        'home_label': scoring.HOME_LABELS[inputs['home_status']],
        'scenarios': scoring.scenarios(inputs),
        'max_low': scoring.max_amount_for_band(inputs, 'LOW'),
        'max_medium': scoring.max_amount_for_band(inputs, 'MEDIUM'),
        'max_burden': scoring.max_amount_for_burden(inputs),
        'burden_ok': result.total_burden <= settings.DEBT_BURDEN_LIMIT,
        'meta': scoring.model_meta(),
    }


def _band_rows(meta):
    """The four bands with their real test-set figures, for the proof tables."""
    cuts = meta['band_cutoffs']
    edges = [0.0, cuts['LOW'], cuts['MEDIUM'], cuts['HIGH'], None]
    return [{'band': b, 'label': scoring.BAND_LABELS[b], 'share': meta['bands'][b]['share'] * 100,
             'observed': meta['bands'][b]['observed_default_rate'] * 100,
             'lo': edges[i] * 100, 'hi': edges[i + 1] * 100 if edges[i + 1] is not None else None}
            for i, b in enumerate(scoring.BANDS)]


def _plain(v):
    """300000.00 -> 300000, 12.50 -> 12.5 (for numbers inside form boxes)."""
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else v.normalize()
    return v


def _whatif_forms(inputs, name='', reference=''):
    """Editable what-if form plus a hidden copy of the original answers."""
    initial = {**{k: _plain(v) for k, v in inputs.items()}, 'applicant_name': name, 'reference': reference}
    return (AssessmentForm(initial=initial, require_name=False),
            AssessmentForm(initial=initial, prefix='base', require_name=False))


@require_GET
def home(request):
    """Landing page. Every figure on it is computed by the real model from sample applicants."""
    meta = scoring.model_meta()
    board = []
    for row in BOARD:
        r = scoring.assess(row['inputs'])
        board.append({**row, 'result': r, 'purpose_label': scoring.PURPOSE_LABELS[row['inputs']['purpose']]})
    walk_in = WALKTHROUGH['inputs']
    walk = scoring.assess(walk_in)
    return render(request, 'loans/home.html', {
        'meta': meta, 'board': board,
        'walk': {**WALKTHROUGH, 'result': walk, 'scenarios': scoring.scenarios(walk_in),
                 'max_low': scoring.max_amount_for_band(walk_in, 'LOW'),
                 'purpose_label': scoring.PURPOSE_LABELS[walk_in['purpose']]},
        'total_loans': meta['rows']['train'] + meta['rows']['validation'] + meta['rows']['test'],
        'band_rows': _band_rows(meta), 'open_row': OPEN_ROW,
    })


@require_http_methods(['GET', 'POST'])
def check(request):
    """The risk check form. Signed-in officers get the result saved;
    everyone else sees it once and nothing is stored."""
    signed_in = request.user.is_authenticated
    if request.method == 'GET':
        return render(request, 'loans/check.html', {'form': AssessmentForm(require_name=signed_in)})

    if not allowed(request, 'check_user' if signed_in else 'check_anon'):
        return _too_many(request)

    form = AssessmentForm(request.POST, require_name=signed_in)
    if not allowance.status(request).can_check:
        form.is_valid()     # keep the typed answers on the page behind the window
        form._errors = {}
        return render(request, 'loans/check.html', {'form': form, **paywall_context(request)}, status=402)
    if not form.is_valid():
        return render(request, 'loans/check.html', {'form': form}, status=400)
    if signed_in and not allowance.spend(request):
        return render(request, 'loans/check.html', {'form': form, **paywall_context(request)}, status=402)

    inputs = form.inputs()
    result = scoring.assess(inputs)

    if signed_in:
        a = form.save(commit=False)
        a.created_by = request.user
        a.emi = round(result.emi, 2)
        a.probability = result.probability
        a.percentile = result.percentile
        a.band = result.band
        a.factors = result.factors
        a.warnings = []
        a.model_version = scoring.model_meta()['version']
        a.save()
        messages.success(request, _('Assessment saved.'))
        return redirect('assessment', pk=a.pk)

    whatif_form, base_form = _whatif_forms(inputs, form.cleaned_data.get('applicant_name', ''))
    # Count the check before rendering, so the page already shows what is left.
    request.anon_checks_spent = 1
    response = render(request, 'loans/result.html', {
        **_result_context(inputs, result),
        'name': form.cleaned_data.get('applicant_name') or _('Applicant'),
        'saved': None, 'whatif_form': whatif_form, 'base_form': base_form, 'whatif_fields': WHATIF_FIELDS,
    })
    return allowance.remember_anon(request, response)


@require_POST
def whatif(request):
    """Re-score with changed numbers and compare with the original. Never saved."""
    if not allowed(request, 'check_user' if request.user.is_authenticated else 'check_anon'):
        return _too_many(request)
    base = AssessmentForm(request.POST, prefix='base', require_name=False)
    new = AssessmentForm(request.POST, require_name=False)
    if not base.is_valid():
        messages.error(request, _('The original answers were missing. Please start a new check.'))
        return redirect('check')
    base_inputs = base.inputs()
    name = base.cleaned_data.get('applicant_name') or _('Applicant')
    reference = base.cleaned_data.get('reference', '')
    source_id = request.POST.get('source_id', '')
    source_id = source_id if source_id.isdigit() else ''
    base_form = AssessmentForm(initial={**{k: _plain(v) for k, v in base_inputs.items()},
                                        'applicant_name': name, 'reference': reference},
                               prefix='base', require_name=False)

    if not new.is_valid():
        base_result = scoring.assess(base_inputs)
        return render(request, 'loans/result.html', {
            **_result_context(base_inputs, base_result),
            'name': name, 'whatif_form': new, 'base_form': base_form,
            'whatif_fields': WHATIF_FIELDS, 'whatif_errors': True, 'source_id': source_id,
        }, status=400)

    new_inputs = new.inputs()
    result = scoring.assess(new_inputs)
    base_result = scoring.assess(base_inputs)
    whatif_form, _unused = _whatif_forms(new_inputs, name, reference)

    def show(f, v):
        return taka(v) if f in ('loan_amount', 'monthly_income', 'existing_emi') else plain(v)

    changes = [(new[f].label, show(f, base_inputs[f]), show(f, new_inputs[f]))
               for f in WHATIF_FIELDS if base_inputs[f] != new_inputs[f]]
    save_form = AssessmentForm(initial={**{k: _plain(v) for k, v in new_inputs.items()},
                                        'applicant_name': name, 'reference': reference})
    return render(request, 'loans/result.html', {
        **_result_context(new_inputs, result),
        'name': name, 'whatif_form': whatif_form, 'base_form': base_form, 'whatif_fields': WHATIF_FIELDS,
        'compare': base_result, 'changes': changes, 'save_form': save_form, 'source_id': source_id,
    })


def _visible(request):
    qs = Assessment.objects.select_related('created_by')
    return qs if request.user.is_staff else qs.filter(created_by=request.user)


@login_required
@require_http_methods(['GET', 'POST'])
def assessment(request, pk):
    a = get_object_or_404(_visible(request), pk=pk)
    if request.method == 'POST':
        form = DecisionForm(request.POST, instance=a)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.decided_at = None if obj.decision == 'PENDING' else timezone.now()
            obj.save()
            messages.success(request, _('Decision recorded.'))
            return redirect('assessment', pk=a.pk)
    else:
        form = DecisionForm(instance=a)

    inputs = a.inputs()
    result = scoring.assess(inputs)
    # Show the score as it was saved, even if the model has changed since;
    # the sentences are written in the viewer's language.
    result.probability, result.band, result.percentile = a.probability, a.band, a.percentile
    result.raising = scoring.with_text(a.factors.get('raising', []), inputs)
    result.lowering = scoring.with_text(a.factors.get('lowering', []), inputs)
    whatif_form, base_form = _whatif_forms(inputs, a.applicant_name, a.reference)
    return render(request, 'loans/result.html', {
        **_result_context(inputs, result),
        'name': a.applicant_name, 'saved': a, 'decision_form': form,
        'whatif_form': whatif_form, 'base_form': base_form, 'whatif_fields': WHATIF_FIELDS,
        'model_changed': a.model_version != scoring.model_meta()['version'],
    })


@login_required
@require_GET
def dashboard(request):
    qs = _visible(request)
    stats = qs.aggregate(
        total=Count('id'), avg=Avg('probability'),
        low=Count('id', filter=Q(band='LOW')), medium=Count('id', filter=Q(band='MEDIUM')),
        high=Count('id', filter=Q(band='HIGH')), very_high=Count('id', filter=Q(band='VERY_HIGH')),
        pending=Count('id', filter=Q(decision='PENDING')),
    )
    for key in ['low', 'medium', 'high', 'very_high']:
        stats[key + '_pct'] = round(100 * stats[key] / stats['total'], 1) if stats['total'] else 0
    stats['high_total'] = stats['high'] + stats['very_high']
    oldest_pending = qs.filter(decision='PENDING').order_by('created_at').first()

    band, decision, q = request.GET.get('band', ''), request.GET.get('decision', ''), request.GET.get('q', '').strip()
    if band in dict(Assessment.BAND_CHOICES):
        qs = qs.filter(band=band)
    if decision in dict(Assessment.DECISION_CHOICES):
        qs = qs.filter(decision=decision)
    if q:
        qs = qs.filter(Q(applicant_name__icontains=q) | Q(reference__icontains=q))

    if request.GET.get('format') == 'csv':
        return _csv(qs)

    page = Paginator(qs, 25).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'loans/dashboard.html', {
        'stats': stats, 'page': page, 'band': band, 'decision': decision, 'q': q,
        'bands': Assessment.BAND_CHOICES, 'decisions': Assessment.DECISION_CHOICES,
        'querystring': params.urlencode(), 'oldest_pending': oldest_pending,
    })


def _csv(qs):
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="loanrisk-{timezone.localdate()}.csv"'
    resp.write('﻿')  # lets Excel read Bangla text correctly
    w = csv.writer(resp)
    w.writerow([_('Date'), _('Applicant'), _('Reference'), _('Loan amount'), _('Rate %'), _('Months'),
                _('Purpose'), _('Monthly income'), _('EMI'), _('Default risk %'), _('Band'), _('Decision'),
                _('Officer')])
    for a in qs:
        w.writerow([timezone.localtime(a.created_at).strftime('%Y-%m-%d %H:%M'), a.applicant_name, a.reference,
                    a.loan_amount, a.interest_rate, a.tenure_months, a.get_purpose_display(), a.monthly_income,
                    a.emi, a.percent, a.get_band_display(), a.get_decision_display(),
                    a.created_by.get_username() if a.created_by else ''])
    return resp


@require_GET
def about(request):
    meta = scoring.model_meta()
    return render(request, 'loans/about.html', {
        'meta': meta, 'band_rows': _band_rows(meta),
        'total_loans': meta['rows']['train'] + meta['rows']['validation'] + meta['rows']['test'],
    })


@require_safe  # GET or HEAD: uptime monitors check with HEAD
def health(request):
    return JsonResponse({'ok': True, 'model': scoring.model_meta()['version']})


class LoginView(auth_views.LoginView):
    template_name = 'registration/login.html'
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        if not allowed(request, 'login'):
            return _too_many(request)
        return super().post(request, *args, **kwargs)
