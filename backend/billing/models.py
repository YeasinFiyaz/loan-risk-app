from datetime import timedelta

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Allowance(models.Model):
    """How many checks an account has: the free ones it has used, the paid ones left,
    or no limit at all (staff, and institutions that own or license Loanrisk)."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='allowance')
    free_used = models.PositiveIntegerField(_('free checks used'), default=0)
    credits = models.PositiveIntegerField(_('paid checks left'), default=0)
    credits_until = models.DateTimeField(_('paid checks valid until'), null=True, blank=True,
                                         help_text=_('Empty means they do not run out.'))
    unlimited = models.BooleanField(_('no limit'), default=False,
                                    help_text=_('Tick for an institution that owns or licenses Loanrisk.'))

    class Meta:
        verbose_name = _('check allowance')
        verbose_name_plural = _('check allowances')

    def __str__(self):
        return f'{self.user} ({self.credits} paid left)'

    def live_credits(self, now=None):
        """Paid checks that can still be used: none once the validity date has passed."""
        now = now or timezone.now()
        return self.credits if self.credits_until is None or self.credits_until > now else 0


class Purchase(models.Model):
    PENDING, APPROVED, REJECTED = 'pending', 'approved', 'rejected'
    STATUS_CHOICES = [(PENDING, _('Waiting for confirmation')), (APPROVED, _('Checks added')),
                      (REJECTED, _('Payment not found'))]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='purchases')
    pack = models.CharField(_('pack'), max_length=20)
    checks = models.PositiveIntegerField(_('checks'))
    price_usd = models.DecimalField(_('price (US$)'), max_digits=8, decimal_places=2)
    amount_bdt = models.PositiveIntegerField(_('amount (৳)'))
    days = models.PositiveIntegerField(_('valid for (days)'), default=0)
    valid_until = models.DateTimeField(_('valid until'), null=True, blank=True)
    method = models.CharField(_('method'), max_length=20, default='bkash')
    sender_number = models.CharField(_('sent from'), max_length=14)
    trx_id = models.CharField(_('transaction ID'), max_length=20, unique=True)
    status = models.CharField(_('status'), max_length=10, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    created_at = models.DateTimeField(_('sent'), auto_now_add=True)
    decided_at = models.DateTimeField(_('decided'), null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='+')

    class Meta:
        ordering = ['-created_at']
        verbose_name = _('purchase')
        verbose_name_plural = _('purchases')

    def __str__(self):
        return f'{self.user} · {self.checks} checks · {self.trx_id}'

    @classmethod
    def approve(cls, pk, by):
        """Add the checks once. Returns True if this call approved it.

        The validity clock starts now, at confirmation. Checks still left from an
        earlier pack join this one and take the later of the two dates, so buying
        again never shortens anything; checks whose date has passed are dropped."""
        from . import packs
        with transaction.atomic():
            p = cls.objects.select_for_update().filter(pk=pk, status=cls.PENDING).first()
            if p is None:
                return False
            now = timezone.now()
            until = now + timedelta(days=p.days or packs.days_for(p.pack))
            Allowance.objects.get_or_create(user=p.user)
            a = Allowance.objects.select_for_update().get(user=p.user)
            left = a.live_credits(now)
            if left and a.credits_until and a.credits_until > until:
                until = a.credits_until
            a.credits, a.credits_until = left + p.checks, until
            a.save(update_fields=['credits', 'credits_until'])
            p.status, p.decided_at, p.decided_by, p.valid_until = cls.APPROVED, now, by, until
            p.save(update_fields=['status', 'decided_at', 'decided_by', 'valid_until'])
            return True

    @classmethod
    def reject(cls, pk, by):
        return bool(cls.objects.filter(pk=pk, status=cls.PENDING).update(
            status=cls.REJECTED, decided_at=timezone.now(), decided_by=by))
