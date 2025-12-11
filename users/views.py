from django.shortcuts import render

# Create your views here.
# users/views.py
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny  # Allows unauthenticated access
from .serializers import UserRegistrationSerializer


class UserRegistrationView(APIView):
    # Registration must be accessible without a token
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = UserRegistrationSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            # Success response
            return Response({"message": "User registered successfully"}, status=status.HTTP_201_CREATED)

        # Validation error response
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)