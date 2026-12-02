from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import scoring
from .forms import AssessmentForm
from .models import Assessment
from .templatetags.money import taka

GOOD = {
    'applicant_name': 'Rahima Begum', 'reference': 'BR-1021',
    'loan_amount': '300000', 'interest_rate': '12', 'tenure_months': '36', 'purpose': 'small_business',
    'monthly_income': '60000', 'existing_emi': '5000', 'employment_years': '6', 'home_status': 'RENT',
    'credit_history_years': '8',
    'late_payments_2y': '0', 'recent_applications_6m': '1', 'legal_records': '0', 'bankruptcies': '0',
}


def clean_inputs(data=None):
    form = AssessmentForm(data or GOOD)
    assert form.is_valid(), form.errors
    return form.inputs()


class ScoringTests(TestCase):
    def test_emi_matches_bank_formula(self):
        self.assertAlmostEqual(scoring.emi(100000, 12, 12), 8884.88, places=2)
        self.assertAlmostEqual(scoring.emi(120000, 0, 12), 10000)
        self.assertAlmostEqual(scoring.principal_for_emi(scoring.emi(500000, 14, 48), 14, 48), 500000, places=2)

    def test_assess_returns_sensible_result(self):
        r = scoring.assess(clean_inputs())
        self.assertTrue(0 < r.probability < 1)
        self.assertIn(r.band, scoring.BANDS)
        self.assertTrue(0 <= r.percentile <= 100)
        self.assertAlmostEqual(r.emi, scoring.emi(300000, 12, 36), places=6)
        self.assertTrue(r.raising or r.lowering)

    def test_smaller_loan_never_riskier(self):
        inp = clean_inputs()
        amounts = [50000, 100000, 200000, 300000, 600000, 1200000]
        probs = scoring.probabilities([{**inp, 'loan_amount': a} for a in amounts])
        self.assertEqual(probs, sorted(probs))

    def test_bad_history_raises_risk(self):
        inp = clean_inputs()
        good, bad = scoring.probabilities([inp, {**inp, 'late_payments_2y': 3, 'bankruptcies': 1}])
        self.assertGreater(bad, good)

    def test_max_amount_for_low_band_is_low(self):
        inp = clean_inputs()
        best = scoring.max_amount_for_band(inp, 'LOW')
        if best:
            p = scoring.probabilities([{**inp, 'loan_amount': best}])[0]
            self.assertEqual(scoring.band_for(p, scoring.model_meta()), 'LOW')

    def test_debt_burden_limit(self):
        inp = clean_inputs()
        amount = scoring.max_amount_for_burden(inp, 50)
        total = scoring.derived({**inp, 'loan_amount': amount})['total_burden']
        self.assertLessEqual(total, 50.0001)

    def test_warns_when_outside_training_range(self):
        r = scoring.assess({**clean_inputs(), 'loan_amount': 3000000, 'tenure_months': 12})
        self.assertTrue(any('outside' in w for w in r.warnings))
        self.assertTrue(any('3- and 5-year' in w for w in r.warnings))

    def test_no_warning_for_having_no_other_debt(self):
        r = scoring.assess({**clean_inputs(), 'existing_emi': 0})
        self.assertFalse(any('Existing instalments' in w for w in r.warnings))


class FormTests(TestCase):
    def test_instalments_must_be_below_income(self):
        f = AssessmentForm({**GOOD, 'existing_emi': '60000'})
        self.assertFalse(f.is_valid())
        self.assertIn('existing_emi', f.errors)

    def test_late_payments_need_credit_history(self):
        f = AssessmentForm({**GOOD, 'credit_history_years': '0', 'late_payments_2y': '2'})
        self.assertIn('credit_history_years', f.errors)

    def test_negative_and_huge_values_rejected(self):
        f = AssessmentForm({**GOOD, 'monthly_income': '-5', 'interest_rate': '95', 'tenure_months': '1'})
        self.assertFalse(f.is_valid())
        for field in ['monthly_income', 'interest_rate', 'tenure_months']:
            self.assertIn(field, f.errors)

    def test_unknown_purpose_rejected(self):
        self.assertIn('purpose', AssessmentForm({**GOOD, 'purpose': 'casino'}).errors)


class FormatTests(TestCase):
    def test_taka_uses_lakh_grouping(self):
        self.assertEqual(taka(1250000), '৳12,50,000')
        self.assertEqual(taka(999), '৳999')
        self.assertEqual(taka('125000000.40'), '৳12,50,00,000')


class ViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.officer = User.objects.create_user('officer1', password='pass-12345-x')
        self.other = User.objects.create_user('officer2', password='pass-12345-x')
        self.boss = User.objects.create_user('manager', password='pass-12345-x', is_staff=True)

    def test_public_pages_and_no_javascript(self):
        for name in ['home', 'check', 'about', 'login']:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200, name)
            self.assertNotIn('<script', resp.content.decode().lower(), name)

    def test_anonymous_check_is_not_saved(self):
        resp = self.client.post(reverse('check'), GOOD)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Estimated chance of default')
        self.assertContains(resp, 'was not saved')
        self.assertNotIn('<script', resp.content.decode().lower())
        self.assertEqual(Assessment.objects.count(), 0)

    def test_invalid_form_shows_errors(self):
        resp = self.client.post(reverse('check'), {**GOOD, 'monthly_income': ''})
        self.assertEqual(resp.status_code, 400)
        self.assertContains(resp, 'Please correct', status_code=400)

    def test_officer_check_is_saved_and_private(self):
        self.client.login(username='officer1', password='pass-12345-x')
        resp = self.client.post(reverse('check'), GOOD)
        a = Assessment.objects.get()
        self.assertRedirects(resp, reverse('assessment', args=[a.pk]))
        self.assertEqual(a.created_by, self.officer)
        self.assertEqual(self.client.get(reverse('assessment', args=[a.pk])).status_code, 200)

        self.client.login(username='officer2', password='pass-12345-x')
        self.assertEqual(self.client.get(reverse('assessment', args=[a.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('dashboard')), 'Rahima')

        self.client.login(username='manager', password='pass-12345-x')
        self.assertEqual(self.client.get(reverse('assessment', args=[a.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse('dashboard')), 'Rahima')

    def test_dashboard_needs_login(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp['Location'])

    def test_decision_and_csv(self):
        self.client.login(username='officer1', password='pass-12345-x')
        self.client.post(reverse('check'), GOOD)
        a = Assessment.objects.get()
        self.client.post(reverse('assessment', args=[a.pk]), {'decision': 'APPROVED', 'decision_note': 'Guarantor added'})
        a.refresh_from_db()
        self.assertEqual(a.decision, 'APPROVED')
        self.assertIsNotNone(a.decided_at)
        csv = self.client.get(reverse('dashboard') + '?format=csv&decision=APPROVED')
        self.assertEqual(csv['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('Rahima Begum', csv.content.decode('utf-8-sig'))

    def test_whatif_compares_and_does_not_save(self):
        data = {**{f'base-{k}': v for k, v in GOOD.items()}, **GOOD, 'loan_amount': '150000'}
        resp = self.client.post(reverse('whatif'), data)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'What-if result')
        self.assertContains(resp, 'Before:')
        self.assertEqual(Assessment.objects.count(), 0)

    def test_anonymous_rate_limit(self):
        limit = 20
        for _ in range(limit):
            self.assertNotEqual(self.client.post(reverse('check'), {}).status_code, 429)
        self.assertEqual(self.client.post(reverse('check'), {}).status_code, 429)

    def test_login_rate_limit(self):
        for _ in range(10):
            self.client.post(reverse('login'), {'username': 'x', 'password': 'y'})
        self.assertEqual(self.client.post(reverse('login'), {'username': 'x', 'password': 'y'}).status_code, 429)

    def test_health(self):
        self.assertEqual(self.client.get(reverse('health')).json()['ok'], True)


@override_settings(DEBUG=False)
class ProductionSettingsTests(TestCase):
    def test_unknown_page_is_404_page(self):
        resp = self.client.get('/no-such-page/')
        self.assertEqual(resp.status_code, 404)
