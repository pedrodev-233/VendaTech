import hashlib

from django.core.cache import cache
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .serializers import ProductSerializer, MonthlyResultSerializer, EmployeeSerializer, SalesRecordSerializer

from .models import Employee, MonthlyResult, Product, SalesRecord

LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW = 15 * 60


def _login_failure_cache_key(username, ip_address):
    identity = f'{username.casefold()}:{ip_address}'
    digest = hashlib.sha256(identity.encode('utf-8')).hexdigest()
    return f'login-failures:{digest}'


def _record_login_failure(key):
    if not cache.add(key, 1, timeout=LOGIN_FAILURE_WINDOW):
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=LOGIN_FAILURE_WINDOW)


# Create your views here.
def index(request):
    print('Servidor iniciado com sucesso!')
    
    return render(request, 'core/index.html')

def page_not_found(request, exception):
    return render(request, 'core/404.html', status=404)

def politicas(request):
    return render(request, 'core/politica.html')

def auth(request):
    if request.method == 'POST':
        name = (request.POST.get('user') or '').strip()
        password = request.POST.get('password') or ''
        ip_address = request.META.get('REMOTE_ADDR', '')
        failure_key = _login_failure_cache_key(name, ip_address)

        if cache.get(failure_key, 0) >= LOGIN_FAILURE_LIMIT:
            return render(request, 'core/auth.html', {
                'error': 'Muitas tentativas de acesso. Aguarde 15 minutos e tente novamente.'
            })

        user = authenticate(request, username=name, password=password)

        if user is not None:
            cache.delete(failure_key)
            login(request, user)
            if user.is_superuser:
                return redirect('manage_accounts')
            return redirect('dashboard')
        else:
            _record_login_failure(failure_key)
            return render(request, 'core/auth.html', {'error': 'Credenciais inválidas. Tente novamente.'})
    
    return render(request, 'core/auth.html')

def register(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')

        # Verifica se o email já está cadastrado
        if User.objects.filter(username=email).exists():
            return render(request, 'core/register.html', {
                'error': 'Este email já está cadastrado.'
            })

        try:
            validate_password(password or '', User(username=username, email=email))
        except ValidationError as error:
            return render(request, 'core/register.html', {
                'error': ' '.join(error.messages)
            })

        # Cria o usuário 
        new_user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )

        # Faz login automaticamente
        login(request, new_user)

        return redirect('dashboard')

    return render(request, 'core/register.html')

@login_required(login_url='auth')
def dashboard(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'delete_own_account':
            account = request.user
            username = account.username
            logout(request)
            account.delete()
            return redirect('auth')

        # Ações de criar registros:
        if action == 'product':
            Product.objects.create(
                owner=request.user,
                name=request.POST.get('name'),
                value=request.POST.get('value')
            )

        elif action == 'result':
            MonthlyResult.objects.create(
                owner=request.user,
                month=request.POST.get('month'),
                expenses=request.POST.get('expenses'),
                profit=request.POST.get('profit')
            )

        elif action == 'employee':
            Employee.objects.create(
                owner=request.user,
                name=request.POST.get('name'),
                role=request.POST.get('role'),
                salary=request.POST.get('salary')
            )

        elif action == 'sale':
            SalesRecord.objects.create(
                owner=request.user,
                product_id=request.POST.get('product'),
                quantity=request.POST.get('quantity'),
                method_of_payment=request.POST.get('method_of_payment'),
                sale_date=request.POST.get('sale_date')
            )


        # Ações de deletar registros:
        if action == 'delete_product':
            Product.objects.filter(
                id=request.POST.get('record_id'),
                owner=request.user
            ).delete()

        elif action == 'delete_result': 
            MonthlyResult.objects.filter(
                id=request.POST.get('record_id'),
                owner=request.user
            ).delete()

        elif action == 'delete_employee':
            Employee.objects.filter(
                id=request.POST.get('record_id'),
                owner=request.user
            ).delete()

        return redirect('dashboard')

    context = {
        'products': Product.objects.filter(owner=request.user),
        'results': MonthlyResult.objects.filter(owner=request.user),
        'employees': Employee.objects.filter(owner=request.user),
        'sales': SalesRecord.objects.filter(owner=request.user),
    }

    return render(request, 'core/dashboard.html', context)


@login_required(login_url='auth')
def page_report(request):
    
    return render(request, 'core/report.html')


@login_required(login_url='auth')
def account_settings(request):
    user = request.user

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'update_account':
            username = (request.POST.get('username') or '').strip()
            email = (request.POST.get('email') or '').strip()
            password = request.POST.get('password', '').strip()
            password_confirm = request.POST.get('password_confirm', '').strip()

            if not username or not email:
                return render(request, 'core/account_settings.html', {
                    'user': user,
                    'error': 'Nome de usuário e email são obrigatórios.'
                })

            if User.objects.filter(username__iexact=username).exclude(pk=user.pk).exists():
                return render(request, 'core/account_settings.html', {
                    'user': user,
                    'error': 'Este nome de usuário já está em uso.'
                })

            if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
                return render(request, 'core/account_settings.html', {
                    'user': user,
                    'error': 'Este email já está cadastrado para outra conta.'
                })

            if password or password_confirm:
                if password != password_confirm:
                    return render(request, 'core/account_settings.html', {
                        'user': user,
                        'error': 'As senhas não coincidem.'
                    })

            if password:
                try:
                    validate_password(password, User(username=username, email=email))
                except ValidationError as error:
                    return render(request, 'core/account_settings.html', {
                        'user': user,
                        'error': ' '.join(error.messages)
                    })

            user.username = username
            user.email = email
            if password:
                user.set_password(password)
            user.save()

            return render(request, 'core/account_settings.html', {
                'user': user,
                'success': 'Dados da conta atualizados com sucesso.'
            })

        elif action == 'delete_account':
            current_password = request.POST.get('delete_password', '')

            if not user.check_password(current_password):
                return render(request, 'core/account_settings.html', {
                    'user': user,
                    'error': 'Senha incorreta. Não foi possível excluir a conta.'
                })

            username = user.username
            logout(request)
            user.delete()
            return redirect('auth')

    return render(request, 'core/account_settings.html', {'user': user})


@login_required(login_url='auth')
def manage_accounts(request):
    if not request.user.is_superuser:
        return redirect('index')

    if request.method == 'POST':
        action = request.POST.get('action', '')
        account = get_object_or_404(
            User,
            pk=request.POST.get('user_id'),
            is_superuser=False,
        )

        if action == 'block_account':
            account.is_active = False
            account.save(update_fields=['is_active'])
            return render(request, f'A conta {account.username} foi bloqueada.')
        elif action == 'activate_account':
            account.is_active = True
            account.save(update_fields=['is_active'])
            return render(request, f'A conta {account.username} foi reativada.')
        elif action == 'delete_account':
            username = account.username
            account.delete()
            return render(request, f'A conta {username} foi excluída.')
        else:
            return render(request, 'core/manage_accounts.html', {'error': 'Ação não permitida.'})

    accounts = User.objects.filter(is_superuser=False).order_by('username')
    return render(request, 'core/manage_accounts.html', {'accounts': accounts})


# APIs
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def API_relatorio(request):
    products = ProductSerializer(
        Product.objects.filter(owner=request.user),many=True).data

    results = MonthlyResultSerializer(
        MonthlyResult.objects.filter(owner=request.user), many=True).data

    employees = EmployeeSerializer(
        Employee.objects.filter(owner=request.user), many=True).data

    sales = SalesRecordSerializer(
        SalesRecord.objects.filter(owner=request.user), many=True).data

    dados = {
        'products': products,
        'results': results,
        'employees': employees,
        'sales': sales,
    }
    return Response(dados)
