# budgeting/models.py
from django.db import models
from django.conf import settings


# from django.contrib.auth.models import User (Using settings.AUTH_USER_MODEL is best practice)

# 1. Category Model (Handles Global and Custom Categories)
class Category(models.Model):
    # CharField: Stores short strings.
    name = models.CharField(max_length=50)
    icon = models.CharField(max_length=50, blank=True, null=True)  # Optional icon name
    color_code = models.CharField(max_length=7, default='#3498db')  # Stores hex color for UI

    # is_global: Boolean to distinguish between predefined and user-created categories.
    is_global = models.BooleanField(default=False)

    # ForeignKey: Establishes a One-to-Many relationship (Many categories belong to One User)
    # settings.AUTH_USER_MODEL: Best practice way to reference Django's User model
    # on_delete=models.CASCADE: If the owner (User) is deleted, their custom categories are also deleted.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,  # Allows this field to be empty (for Global categories)
        blank=True
    )

    class Meta:
        verbose_name_plural = "Categories"
        # unique_together: Ensures a user cannot create two custom categories with the same name.
        unique_together = ('name', 'owner',)

    def __str__(self):
        # A helpful string representation for the Django Admin interface
        status = "(Custom)" if self.owner else "(Global)"
        return f"{self.name} {status}"


# 2. Transaction Model
class Transaction(models.Model):
    # ForeignKey: Links every transaction back to the user who created it.
    # related_name='transactions': Allows you to fetch all transactions for a user: user.transactions.all()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='transactions'
    )

    # DecimalField: Essential for financial data to avoid floating-point errors.
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=255)
    # auto_now_add=True: Automatically sets the date when the object is first created.
    date = models.DateField(auto_now_add=True)

    # Choices: Constrains the input to 'expense' or 'income'.
    transaction_type = models.CharField(
        max_length=10,
        choices=[('expense', 'Expense'), ('income', 'Income')],
        default='expense'
    )

    # ForeignKey: Links the transaction to its category.
    # on_delete=models.SET_NULL: If the category is deleted, the transaction remains, but the category field is set to NULL.
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True
    )

    class Meta:
        # Ordering: Default sort order for queries (newest first).
        ordering = ['-date']

    def __str__(self):
        return f"{self.user.username} spent ${self.amount} on {self.description}"