# budgeting/serializers.py
from rest_framework import serializers
from .models import Category, Transaction


# -----------------
# 1. Category Serializer
# -----------------
class CategorySerializer(serializers.ModelSerializer):
    """
    Serializes Category Model data for API transfer.
    """

    class Meta:
        model = Category
        # '__all__' means include every field defined in the Category model
        fields = '__all__'

        # read_only_fields: These fields are sent TO the client, but the client cannot send
        # data for them during POST/PUT requests (they are set by the API logic, not the user input).
        read_only_fields = ('owner', 'is_global',)

    # -----------------


# 2. Transaction Serializer
# -----------------
class TransactionSerializer(serializers.ModelSerializer):
    """
    Serializes Transaction Model data for API transfer.
    """
    # Custom Field:
    # source='category.name' tells DRF to use a database join to fetch the category's name.
    # read_only=True means this is ONLY for display; it's not used when creating a transaction.
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = Transaction
        # We explicitly list the fields here for clarity
        fields = (
            'id', 'amount', 'description', 'date', 'transaction_type',
            'category',  # This is the ForeignKey ID (e.g., 5)
            'category_name'  # This is the human-readable name (e.g., 'Groceries')
        )
        # The user field is set by the API view based on the JWT token, not by the client.
        read_only_fields = ('user',)

    # This method is automatically called by DRF for field-specific validation
    def validate_amount(self, value):
        """
        Check that the amount is greater than zero.
        """
        if value <= 0:
            # Raises a validation error that DRF converts to a 400 response
            raise serializers.ValidationError("Amount must be a positive number.")
        return value