# users/serializers.py
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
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
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            "email", "password", "first_name", "last_name",
            "date_of_birth", "primary_currency",
        ]

    def validate_password(self, value):
        transient_user = User(
            email=self.initial_data.get("email", ""),
            first_name=self.initial_data.get("first_name", ""),
            last_name=self.initial_data.get("last_name", ""),
        )
        try:
            validate_password(value, user=transient_user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class MeUpdateSerializer(serializers.ModelSerializer):
    country = serializers.CharField(source="profile.country", max_length=2, required=False, allow_null=True)
    phone_number = serializers.CharField(source="profile.phone_number", max_length=20, required=False, allow_null=True)
    timezone = serializers.CharField(source="profile.timezone", max_length=64, required=False, allow_null=True)
    avatar_url = serializers.URLField(source="profile.avatar_url", required=False, allow_null=True)

    class Meta:
        model = User
        fields = ["date_of_birth", "primary_currency", "country", "phone_number", "timezone", "avatar_url"]

    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", {})
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if profile_data:
            for attr, value in profile_data.items():
                setattr(instance.profile, attr, value)
            instance.profile.save()
        return instance