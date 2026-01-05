import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'studentscores_project.settings')
django.setup()

from django.contrib.auth.models import User
from courses.models import UserProfile

username = 'ad'
email = 'ad@example.com'
password = '1234'

if not User.objects.filter(username=username).exists():
    user = User.objects.create_superuser(username, email, password)
    # Ensure profile has the admin role
    profile, created = UserProfile.objects.get_or_create(user=user)
    profile.role = 'admin'
    profile.save()
    print(f"Superuser '{username}' created successfully!")
else:
    user = User.objects.get(username=username)
    profile, created = UserProfile.objects.get_or_create(user=user)
    profile.role = 'admin'
    profile.save()
    print(f"User '{username}' already exists, profile updated to admin role.")
