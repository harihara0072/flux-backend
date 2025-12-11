from django.urls import path
from .views import CategoryListCreateAPIView, TransactionListCreateAPIView

urlpatterns = [
    # GET: Fetches categories | POST: Creates a new custom category
    path('categories/', CategoryListCreateAPIView.as_view(), name='category-list-create'),
# GET: Fetches transactions | POST: Creates a new transaction
    path('transactions/', TransactionListCreateAPIView.as_view(), name='transaction-list-create'),
]