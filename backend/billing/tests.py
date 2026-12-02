from datetime import timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from loans.tests import GOOD

from .models import Allowance, Purchase

ANON = {k: v for k, v in GOOD.items()}


@override_settings(FREE_CHECKS=3, BKASH_NUMBER='01700000000', USD_TO_BDT=122)
class CheckLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        translation.activate('en')

    def test_three_free_checks_then_the_window(self):
        for left in (2, 1, 0):
            resp = self.client.post(reverse('check'), ANON)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, f'{left} check')
        resp = self.client.post(reverse('check'), ANON)
        self.assertEqual(resp.status_code, 402)
        html = resp.content.decode()
        self.assertIn('role="dialog"', html)
        self.assertIn('You have used your 3 free checks.', html)
        for checks, usd in ((10, 2), (30, 5), (100, 20)):
            self.assertIn(f'<b>{checks}</b>', html)
            self.assertIn(f'<b>${usd}</b>', html)
        self.assertIn('value="300000"', html)          # the typed answers stay behind the window
        self.assertIn(' inert ', html)
        self.assertNotIn('<script', html.lower())

    def test_invalid_answers_do_not_use_a_check(self):
        self.client.post(reverse('check'), {**ANON, 'monthly_income': ''})
        self.assertContains(self.client.get(reverse('check')), '3 checks left')

    def test_edited_cookie_is_ignored(self):
        self.client.cookies['lr_checks'] = '-50'
        self.assertContains(self.client.get(reverse('check')), '3 checks left')

    def test_bangla_window(self):
        for _ in range(3):
            self.client.post('/bn/check/', ANON)
        resp = self.client.post('/bn/check/', ANON)
        self.assertEqual(resp.status_code, 402)
        self.assertContains(resp, 'বিনামূল্যের', status_code=402)
        self.assertContains(resp, '১০০', status_code=402)


@override_settings(FREE_CHECKS=3, BKASH_NUMBER='01700000000', USD_TO_BDT=122)
class PurchaseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('buyer', 'b@example.com', 'pass-12345-x')
        self.boss = User.objects.create_user('boss', password='pass-12345-x', is_staff=True, is_superuser=True)

    def use_up(self):
        self.client.login(username='buyer', password='pass-12345-x')
        for _ in range(3):
            self.client.post(reverse('check'), GOOD)
        self.assertEqual(self.client.post(reverse('check'), GOOD).status_code, 402)

    def test_buying_needs_an_account(self):
        resp = self.client.get(reverse('buy', args=['starter']))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp['Location'])

    def test_signup_keeps_free_checks_used_before(self):
        self.client.post(reverse('check'), GOOD)
        self.client.post(reverse('check'), GOOD)
        resp = self.client.post(reverse('signup'), {'username': 'newbie', 'email': 'n@example.com',
                                                    'password1': 'Tk-safe-word-91', 'password2': 'Tk-safe-word-91',
                                                    'next': '/plans/'})
        self.assertRedirects(resp, '/plans/')
        self.assertEqual(Allowance.objects.get(user__username='newbie').free_used, 2)

    def test_pay_approve_adds_checks_once(self):
        self.use_up()
        page = self.client.get(reverse('buy', args=['starter']))
        self.assertContains(page, '৳250')
        self.assertContains(page, '01700000000')
        resp = self.client.post(reverse('buy', args=['starter']),
                                {'sender_number': '+880 1712-345678', 'trx_id': '9bh4k2lq7d'})
        self.assertRedirects(resp, reverse('account'))
        p = Purchase.objects.get()
        self.assertEqual((p.sender_number, p.trx_id, p.checks, p.amount_bdt, p.status),
                         ('01712345678', '9BH4K2LQ7D', 10, 250, 'pending'))
        # still blocked until the payment is confirmed, and the window says it is waiting
        self.assertContains(self.client.post(reverse('check'), GOOD), 'waiting for confirmation', status_code=402)

        self.assertTrue(Purchase.approve(p.pk, self.boss))
        self.assertFalse(Purchase.approve(p.pk, self.boss))          # never added twice
        self.assertEqual(Allowance.objects.get(user=self.user).credits, 10)
        self.assertEqual(self.client.post(reverse('check'), GOOD).status_code, 302)
        self.assertEqual(Allowance.objects.get(user=self.user).credits, 9)

    def test_same_trx_id_only_once(self):
        self.client.login(username='buyer', password='pass-12345-x')
        data = {'sender_number': '01712345678', 'trx_id': 'AAAA111122'}
        self.client.post(reverse('buy', args=['desk']), data)
        resp = self.client.post(reverse('buy', args=['branch']), data)
        self.assertContains(resp, 'already been sent', status_code=400)
        self.assertEqual(Purchase.objects.count(), 1)

    def test_bad_number_rejected(self):
        self.client.login(username='buyer', password='pass-12345-x')
        resp = self.client.post(reverse('buy', args=['desk']), {'sender_number': '12345', 'trx_id': 'AAAA111122'})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Purchase.objects.count(), 0)

    def test_admin_action_approves(self):
        p = Purchase.objects.create(user=self.user, pack='branch', checks=100, price_usd=20, amount_bdt=2440,
                                    sender_number='01712345678', trx_id='ZZZZ999988')
        self.client.login(username='boss', password='pass-12345-x')
        self.client.post('/admin/billing/purchase/', {'action': 'approve', '_selected_action': [p.pk]})
        p.refresh_from_db()
        self.assertEqual(p.status, 'approved')
        self.assertEqual(Allowance.objects.get(user=self.user).credits, 100)

    def test_staff_and_unlimited_never_counted(self):
        self.client.login(username='boss', password='pass-12345-x')
        for _ in range(5):
            self.assertEqual(self.client.post(reverse('check'), GOOD).status_code, 302)
        Allowance.objects.create(user=self.user, unlimited=True, free_used=3)
        self.client.login(username='buyer', password='pass-12345-x')
        self.assertEqual(self.client.post(reverse('check'), GOOD).status_code, 302)

    @override_settings(BKASH_NUMBER='')
    def test_buying_off_without_bkash_number(self):
        self.client.login(username='buyer', password='pass-12345-x')
        self.assertContains(self.client.get(reverse('buy', args=['starter'])), 'being set up')
        self.assertEqual(self.client.post(reverse('buy', args=['starter']),
                                          {'sender_number': '01712345678', 'trx_id': 'AAAA111122'}).status_code, 404)


@override_settings(FREE_CHECKS=3, BKASH_NUMBER='01700000000', USD_TO_BDT=122)
class ExpiryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('buyer', 'b@example.com', 'pass-12345-x')
        self.boss = User.objects.create_user('boss', password='pass-12345-x', is_staff=True)
        Allowance.objects.create(user=self.user, free_used=3)
        self.client.login(username='buyer', password='pass-12345-x')

    def buy(self, code, trx):
        self.client.post(reverse('buy', args=[code]), {'sender_number': '01712345678', 'trx_id': trx})
        p = Purchase.objects.get(trx_id=trx)
        Purchase.approve(p.pk, self.boss)
        p.refresh_from_db()
        return p

    def test_clock_starts_at_confirmation(self):
        p = self.buy('desk', 'DESK000001')
        self.assertEqual((p.checks, p.days), (30, 90))
        self.assertAlmostEqual((p.valid_until - timezone.now()).total_seconds(), 90 * 86400, delta=60)
        self.assertEqual(Allowance.objects.get(user=self.user).credits_until, p.valid_until)

    def test_expired_checks_cannot_be_used(self):
        self.buy('starter', 'STAR000001')
        Allowance.objects.filter(user=self.user).update(credits_until=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.post(reverse('check'), GOOD).status_code, 402)
        self.assertContains(self.client.get(reverse('account')), 'ran out unused')

    def test_buying_again_carries_left_over_to_the_later_date(self):
        self.buy('starter', 'STAR000002')                    # 10 checks, 30 days
        self.client.post(reverse('check'), GOOD)             # 9 left
        p = self.buy('branch', 'BRAN000001')                 # +100, 180 days
        a = Allowance.objects.get(user=self.user)
        self.assertEqual((a.credits, a.credits_until), (109, p.valid_until))
        q = self.buy('starter', 'STAR000003')                # a short pack never shortens the date
        a.refresh_from_db()
        self.assertEqual((a.credits, a.credits_until), (119, p.valid_until))
        self.assertEqual(q.valid_until, p.valid_until)

    def test_expired_left_over_is_not_carried(self):
        self.buy('starter', 'STAR000004')
        Allowance.objects.filter(user=self.user).update(credits_until=timezone.now() - timedelta(days=1))
        self.buy('starter', 'STAR000005')
        self.assertEqual(Allowance.objects.get(user=self.user).credits, 10)

    def test_warning_in_the_last_week(self):
        self.buy('starter', 'STAR000006')
        Allowance.objects.filter(user=self.user).update(credits_until=timezone.now() + timedelta(days=3))
        self.assertContains(self.client.get(reverse('account')), 'Buy any pack before then')

    def test_checkout_themes(self):
        url = reverse('buy', args=['branch'])
        bk = self.client.get(url).content.decode()
        self.assertIn('theme-bkash', bk)
        self.assertIn('Confirm payment', bk)
        self.assertIn('180 days', bk)
        for pay in ('visa', 'mastercard'):
            html = self.client.get(url, {'pay': pay}).content.decode()
            self.assertIn(f'theme-{pay}', html)
            self.assertIn('$20.00', html)
            self.assertNotIn('name="card', html)             # card numbers are never typed on Loanrisk
            self.assertNotIn('<script', html.lower())
        self.assertIn('theme-bkash', self.client.get(url, {'pay': 'paypal'}).content.decode())


class AdminDashboardTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_user('boss', password='x-pass-123', is_staff=True, is_superuser=True)
        self.buyer = User.objects.create_user('buyer', password='x-pass-123')
        self.p = Purchase.objects.create(user=self.buyer, pack='desk', checks=30, price_usd=5, amount_bdt=610,
                                         days=90, sender_number='01711111111', trx_id='TRX1001')
        self.client.force_login(self.boss)

    def url(self, verdict, pk=None):
        return reverse('admin:decide_payment', args=[pk or self.p.pk, verdict])

    def test_section_links_open_the_main_list(self):
        for app, model in [('billing', 'purchase'), ('loans', 'assessment'), ('auth', 'user')]:
            for prefix in ('', '/bn'):
                resp = self.client.get(f'{prefix}/admin/{app}/')
                self.assertRedirects(resp, f'{prefix}/admin/{app}/{model}/', fetch_redirect_response=False)
                self.assertEqual(self.client.get(resp['Location']).status_code, 200)

    def test_dashboard_shows_the_waiting_payment(self):
        resp = self.client.get('/admin/')
        self.assertContains(resp, 'Payment queue')
        self.assertContains(resp, 'TRX1001')
        self.assertContains(resp, 'class="lr-count"')
        self.assertContains(self.client.get('/admin/billing/purchase/'), 'formaction="%s"' % self.url('approve'))

    def test_one_click_approve_adds_checks_once(self):
        resp = self.client.post(self.url('approve'), HTTP_REFERER='http://testserver/admin/billing/purchase/?status__exact=pending')
        self.assertRedirects(resp, '/admin/billing/purchase/?status__exact=pending', fetch_redirect_response=False)
        self.p.refresh_from_db()
        self.assertEqual(self.p.status, Purchase.APPROVED)
        self.assertEqual(Allowance.objects.get(user=self.buyer).credits, 30)
        self.client.post(self.url('approve'))
        self.assertEqual(Allowance.objects.get(user=self.buyer).credits, 30)

    def test_one_click_reject(self):
        self.assertRedirects(self.client.post(self.url('reject')), '/admin/', fetch_redirect_response=False)
        self.p.refresh_from_db()
        self.assertEqual(self.p.status, Purchase.REJECTED)
        self.assertFalse(Allowance.objects.filter(user=self.buyer, credits__gt=0).exists())

    def test_get_and_outsiders_cannot_decide(self):
        self.assertEqual(self.client.get(self.url('approve')).status_code, 405)
        self.client.force_login(self.buyer)
        self.client.post(self.url('approve'))
        self.p.refresh_from_db()
        self.assertEqual(self.p.status, Purchase.PENDING)

    def test_redirect_never_leaves_the_site(self):
        resp = self.client.post(self.url('reject'), HTTP_REFERER='https://evil.example/admin/x')
        self.assertTrue(resp['Location'].startswith('/admin/'))
