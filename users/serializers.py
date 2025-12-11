# users/serializers.py
from rest_framework import serializers
from django.contrib.auth.models import User  # Using Django's default User model for now


class UserRegistrationSerializer(serializers.ModelSerializer):
    # This field will ensure the user confirms their password
    password2 = serializers.CharField(style={'input_type': 'password'}, write_only=True)

    class Meta:
        model = User
        # Fields the user must provide for registration
        fields = ['username', 'email', 'password', 'password2']
        extra_kwargs = {
            'password': {'write_only': True}
        }

    # Custom validation logic
    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({"password": "Password fields didn't match."})
        return attrs

    # Method to create the user instance after validation
    def create(self, validated_data):
        # We use create_user() to ensure the password is HASHED
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password']
        )
        return user