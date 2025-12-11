# budgeting/management/commands/seed_categories.py
from django.core.management.base import BaseCommand
from budgeting.models import Category

DEFAULT_CATEGORIES = [
    {'name': 'Housing', 'icon': 'house', 'color_code': '#FF5733'},
    {'name': 'Food & Drink', 'icon': 'utensils', 'color_code': '#33FF57'},
    {'name': 'Transportation', 'icon': 'car', 'color_code': '#3357FF'},
    {'name': 'Income', 'icon': 'money-bill', 'color_code': '#FF33A1'},
    {'name': 'Utilities', 'icon': 'bolt', 'color_code': '#FF8D33'},
    {'name': 'Savings', 'icon': 'piggy-bank', 'color_code': '#33FFF6'},
]

class Command(BaseCommand):
    help = 'Seeds the database with initial global categories.'

    def handle(self, *args, **options):
        # We only create categories if none exist
        if Category.objects.filter(is_global=True).exists():
            self.stdout.write(self.style.WARNING('Global categories already exist. Skipping seeding.'))
            return

        for category_data in DEFAULT_CATEGORIES:
            Category.objects.create(
                name=category_data['name'],
                icon=category_data['icon'],
                color_code=category_data['color_code'],
                is_global=True, # Mark as global
                owner=None      # Global categories have no owner
            )
            self.stdout.write(self.style.SUCCESS(f'Successfully created global category: {category_data["name"]}'))

        self.stdout.write(self.style.SUCCESS('Database seeding complete.'))