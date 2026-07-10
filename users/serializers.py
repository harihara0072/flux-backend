# users/serializers.py
from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()


class UserProfileSerializer(serializers.Serializer):
    country = serializers.CharField(max_length=2, required=False, allow_null=True)
    phone_number = serializers.CharField(max_length=20, required=False, allow_null=True)
    timezone = serializers.CharField(max_length=64, required=False, allow_null=True)
    avatar_url = serializers.URLField(required=False, allow_null=True)


class UserSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    profile = UserProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name",
            "date_of_birth", "primary_currency", "profile",
        ]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = [
            "email", "password", "first_name", "last_name",
            "date_of_birth", "primary_currency",
        ]

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)