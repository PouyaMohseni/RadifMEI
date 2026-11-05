"""python manage.py superuser someone@example.org [--off]: make an account a superuser (or not).
The account is made if it does not exist yet (then give it a password: manage.py changepassword <email>)."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Make an account a superuser (approves pieces, edits the examples, opens /admin/)."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--off", action="store_true", help="Make it an ordinary account again.")

    def handle(self, email, off, **kw):
        User = get_user_model()
        email = email.strip().lower()
        u = User.objects.filter(email__iexact=email).first()
        if not u:
            u = User.objects.create_user(username=email[:150], email=email)
            u.set_unusable_password()
        u.is_superuser = u.is_staff = not off
        u.save()
        self.stdout.write(f"{email}: {'an ordinary account' if off else 'superuser'}. "
                          + ("" if off or u.has_usable_password() else "It has no password yet: python manage.py changepassword " + u.username))
