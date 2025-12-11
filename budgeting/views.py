from django.shortcuts import render

# Create your views here.
# budgeting/views.py
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from .models import Category, Transaction
from .serializers import CategorySerializer, TransactionSerializer


# generics.ListCreateAPIView: A powerful generic view that handles both
# 1. GET requests (List multiple objects)
# 2. POST requests (Create a new object)
class CategoryListCreateAPIView(generics.ListCreateAPIView):
    # permission_classes: As discussed, this ensures only users with a valid JWT token can access.
    permission_classes = [IsAuthenticated]
    serializer_class = CategorySerializer

    def get_queryset(self):
        """
        Custom method to determine the set of objects to return for a GET request.
        """
        user = self.request.user  # The user object is attached to the request by JWTAuthentication

        # We return two sets of categories combined (OR operator |)
        # 1. All global categories (is_global=True, owner=NULL)
        # 2. All custom categories owned by the current user (owner=user)
        return Category.objects.filter(is_global=True) | Category.objects.filter(owner=user)

    def perform_create(self, serializer):
        """
        Custom method that runs just before saving a new object (for a POST request).
        """
        # When a user creates a category via the API, it must be their custom category.
        # We automatically set the owner and flag it as non-global.
        serializer.save(owner=self.request.user, is_global=False)


class TransactionListCreateAPIView(generics.ListCreateAPIView):
    # Ensures only authenticated users can access this endpoint
    permission_classes = [IsAuthenticated]
    serializer_class = TransactionSerializer

    def get_queryset(self):
        """
        Custom method to determine the set of transactions for a GET request.
        """
        # CRUCIAL: Filters the transactions to only show the ones belonging to the current user.
        # This prevents users from seeing or altering other users' financial data.
        return Transaction.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        """
        Custom method that runs just before saving a new transaction (for a POST request).
        """
        # CRUCIAL: Automatically sets the 'user' field on the transaction object
        # based on the authenticated user's JWT token.
        serializer.save(user=self.request.user)