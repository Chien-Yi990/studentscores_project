"""
WSGI config for studentscores_project project.
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'studentscores_project.settings')

application = get_wsgi_application()