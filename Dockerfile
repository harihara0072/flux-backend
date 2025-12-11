# Use a Python base image with the desired version
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# Set the working directory
WORKDIR /code

# Install Poetry using pip
RUN pip install poetry

# Copy the Poetry configuration files
COPY pyproject.toml poetry.lock /code/

# Install dependencies using Poetry
# This creates the virtual environment directory (.venv) inside /code
RUN poetry install --no-root --no-interaction --no-ansi

# Copy the rest of the Django project code
COPY . /code/

# The CMD is often overridden by docker-compose, but we keep it clean
CMD ["poetry", "run", "python", "manage.py", "runserver", "0.0.0.0:8000"]