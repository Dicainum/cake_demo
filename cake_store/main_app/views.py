from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q
from .models import Users, Roles, Products, Categories, Brands, Orders, StatusOrders, ProductsInOrders, PickupPoints
from .forms import LoginForm, ProductForm

def login_view(request):
    error = None
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']

            user = Users.objects.filter(email=email, password=password).first()

            if user:
                request.session['user_id'] = user.id
                request.session['role_name'] = user.role.role
                return redirect('product_list')
            else:
                error = 'Неверный логин или пароль'
    else:
        form = LoginForm()

    return render(request, 'main/login.html', {'form': form, 'error': error})

def logout_view(request):
    request.session.flush()
    return redirect('login')

def product_list(request):
    user_role = request.session.get('role_name', 'Гость')
    user_id = request.session.get('user_id')

    full_name = 'Гость'
    if user_id:
        user = Users.objects.filter(id=user_id).first()
        if user:
            full_name = f"{user.first_name} {user.last_name} {user.patronymic or ''}".strip()

    products = Products.objects.all()
    brands = Brands.objects.all()
    categories = Categories.objects.all()

    show_filters = False
    if user_role != 'Гость':
        show_filters = True
        
        search_query = request.GET.get('search', '')
        if search_query:
            products = products.filter(
                Q(name__icontains=search_query) | Q(description__icontains=search_query)
            )

        brand_id = request.GET.get('brand')
        if brand_id and brand_id.isdigit():
            products = products.filter(brand_id=int(brand_id))

        category_id = request.GET.get('category')
        if category_id and category_id.isdigit():
            products = products.filter(category_id=int(category_id))

        p_type = request.GET.get('type')
        if p_type:
            products = products.filter(type__icontains=p_type)

        sort = request.GET.get('sort')
        if sort == 'price_asc':
            products = products.order_by('price')
        elif sort == 'price_desc':
            products = products.order_by('-price')
        elif sort == 'name_asc':
            products = products.order_by('name')
        elif sort == 'discount_desc':
            products = products.order_by('-discount')

    for p in products:
        current_price = p.price if p.price else 0
        if p.discount and p.discount > 0:
            p.total_price = float(current_price) * (1 - p.discount / 100)
        else:
            p.total_price = current_price

    context = {
        'products': products,
        'brands': brands,
        'categories': categories,
        'user_role': user_role,
        'full_name': full_name,
        'show_filters': show_filters,
    }
    return render(request, 'main/product_list.html', context)

def order_list(request):
    role = request.session.get('role_name')
    if role not in ['Менеджер', 'Администратор']:
        return redirect('product_list')

    orders = Orders.objects.select_related('pickup_point', 'users', 'status_order').all()
    statuses = StatusOrders.objects.all()

    search_query = request.GET.get('search', '')
    if search_query:
        orders = orders.filter(
            Q(code__icontains=search_query) | 
            Q(users__first_name__icontains=search_query) |
            Q(users__last_name__icontains=search_query) |
            Q(users__patronymic__icontains=search_query)
        )

    status_id = request.GET.get('status')
    if status_id and status_id.isdigit():
        orders = orders.filter(status_order_id=int(status_id))

    date_filter = request.GET.get('date')
    if date_filter:
        orders = orders.filter(order_date=date_filter)

    sort = request.GET.get('sort')
    if sort == 'date_asc':
        orders = orders.order_by('order_date')
    elif sort == 'date_desc':
        orders = orders.order_by('-order_date')
    elif sort == 'code_asc':
        orders = orders.order_by('code')
    elif sort == 'code_desc':
        orders = orders.order_by('-code')
    else:
        orders = orders.order_by('-order_date')

    for order in orders:
        items = ProductsInOrders.objects.filter(order=order).select_related('product')
        order.items_list = items
        total = 0
        for item in items:
            p = item.product
            price = p.price * (1 - p.discount / 100) if p.discount else p.price
            total += price * item.amount
        order.total_cost = total

    context = {
        'orders': orders,
        'statuses': statuses,
        'user_role': role,
    }
    return render(request, 'main/order_list.html', context)

def product_add(request):
    if request.session.get('role_name') != 'Администратор':
        return redirect('product_list')

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            return redirect('product_list')
    else:
        form = ProductForm()

    return render(request, 'main/product_form.html', {'form': form})

def product_edit(request, product_id):
    if request.session.get('role_name') != 'Администратор':
        return redirect('product_list')

    product = get_object_or_404(Products, id=product_id)

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            return redirect('product_list')
    else:
        form = ProductForm(instance=product)

    return render(request, 'main/product_form.html', {
        'form': form, 
        'is_edit': True, 
        'product': product
    })

def product_delete(request, product_id):
    if request.session.get('role_name') == 'Администратор':
        product = get_object_or_404(Products, id=product_id)
        product.delete()
    return redirect('product_list')

def update_status(request, order_id):
    if request.method == 'POST' and request.session.get('role_name') in ['Менеджер', 'Администратор']:
        order = get_object_or_404(Orders, id=order_id)
        new_status_id = request.POST.get('new_status')
        if new_status_id:
            order.status_order_id = int(new_status_id)
            order.save()
    return redirect('order_list')

def order_add(request):
    if request.session.get('role_name') != 'Администратор':
        return redirect('order_list')

    statuses = StatusOrders.objects.all()
    all_users = Users.objects.all()
    pickup_points = PickupPoints.objects.all()

    if request.method == 'POST':
        order = Orders(
            code=request.POST.get('code'),
            users_id=request.POST.get('users'),
            pickup_point_id=request.POST.get('pickup_point'),
            delivery_date=request.POST.get('delivery_date') or None,
            status_order_id=request.POST.get('status_order') or None,
        )
        order.save()
        return redirect('order_list')

    return render(request, 'main/order_form.html', {
        'statuses': statuses,
        'all_users': all_users,
        'pickup_points': pickup_points,
    })

def order_edit(request, order_id):
    if request.session.get('role_name') != 'Администратор':
        return redirect('order_list')

    order = get_object_or_404(Orders, id=order_id)
    statuses = StatusOrders.objects.all()
    all_users = Users.objects.all()
    pickup_points = PickupPoints.objects.all()

    if request.method == 'POST':
        order.code = request.POST.get('code')
        order.users_id = request.POST.get('users')
        order.pickup_point_id = request.POST.get('pickup_point')
        order.delivery_date = request.POST.get('delivery_date') or None
        order.status_order_id = request.POST.get('status_order') or None
        order.save()
        return redirect('order_list')

    return render(request, 'main/order_form.html', {
        'order': order,
        'is_edit': True,
        'statuses': statuses,
        'all_users': all_users,
        'pickup_points': pickup_points,
    })

def order_delete(request, order_id):
    if request.session.get('role_name') == 'Администратор':
        order = get_object_or_404(Orders, id=order_id)
        order.delete()
    return redirect('order_list')

def user_list(request):
    if request.session.get('role_name') != 'Администратор':
        return redirect('product_list')
    
    users = Users.objects.select_related('role').all()
    return render(request, 'main/user_list.html', {'users': users})

def user_edit(request, user_id):
    if request.session.get('role_name') != 'Администратор':
        return redirect('product_list')
    
    user = get_object_or_404(Users, id=user_id)
    roles = Roles.objects.all()
    
    if request.method == 'POST':
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.role_id = request.POST.get('role')
        user.save()
        return redirect('user_list')
        
    return render(request, 'main/user_form.html', {'user': user, 'roles': roles})