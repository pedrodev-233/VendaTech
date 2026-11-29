from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import SalesRecord, Product


class SalesRecordTest(TestCase):
    def test_sales_record_creation(self):
        user = User.objects.create_user(username='admin@gmail.com',
                                         password='admin123')

        product = Product.objects.create(owner=user,
                                          name='Hamburguer',
                                          value=20.00)

        sales = SalesRecord.objects.create(owner=user,
                                            product=product,
                                            quantity=2,
                                            method_of_payment='Dinheiro',
                                            sale_date='2023-07-01')

        self.assertEqual(sales.owner, user)
        self.assertEqual(sales.product, product)


class PasswordValidationTest(TestCase):
    def test_registration_rejects_short_password(self):
        response = self.client.post(reverse('register'), {
            'username': 'new-user',
            'email': 'new-user@example.com',
            'password': 'short',
        }, secure=True)

        self.assertTrue(response.context['error'])
        self.assertFalse(User.objects.filter(username='new-user').exists())

    def test_account_update_rejects_short_password(self):
        user = User.objects.create_user(
            username='existing-user',
            email='existing-user@example.com',
            password='OriginalPassword123!',
        )
        self.client.force_login(user)

        response = self.client.post(reverse('account_settings'), {
            'action': 'update_account',
            'username': user.username,
            'email': user.email,
            'password': 'short',
            'password_confirm': 'short',
        }, secure=True)

        user.refresh_from_db()
        self.assertTrue(response.context['error'])
        self.assertTrue(user.check_password('OriginalPassword123!'))


class LoginRateLimitTest(TestCase):
    def setUp(self):
        self.username = 'rate-limit-user'
        self.ip_address = '198.51.100.42'
        self.login_url = reverse('auth')
        cache.clear()

    def post_login(self, password, username=None):
        return self.client.post(
            self.login_url,
            {
                'user': username or self.username,
                'password': password,
            },
            REMOTE_ADDR=self.ip_address,
            secure=True,
        )

    def test_login_is_limited_after_five_failed_attempts(self):
        for _ in range(5):
            self.post_login('wrong-password')

        response = self.post_login('wrong-password')

        self.assertContains(response, 'Muitas tentativas de acesso')
        self.assertFalse(User.objects.filter(username=self.username).exists())

    def test_successful_login_clears_failed_attempts(self):
        User.objects.create_user(
            username=self.username,
            password='OriginalPassword123!',
        )
        self.post_login('wrong-password')

        response = self.post_login('OriginalPassword123!')

        self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)
        self.client.logout()

        for _ in range(5):
            response = self.post_login('wrong-password')

        self.assertContains(response, 'Credenciais inválidas')


@override_settings(DEBUG=False)
class ErrorPageTest(TestCase):
    def test_unknown_url_returns_custom_not_found_page(self):
        response = self.client.get('/pagina-inexistente/', secure=True)

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, 'core/404.html')