"""
URL configuration for flux_core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path('admin/', admin.site.urls),

    # Authentication Endpoints
    path('api/v1/auth/', include('users.urls')),  # User Registration
    path('api/v1/auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),  # Login
    path('api/v1/auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),  # Token Refresh

    # Budgeting App URL will go here next
    path('api/v1/budget/', include('budgeting.urls')),

]


