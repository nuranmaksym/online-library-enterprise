from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """v2: лайки рецензий (ManyToMany к пользователям)."""

    dependencies = [
        ("reviews", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="review",
            name="likes",
            field=models.ManyToManyField(
                blank=True,
                help_text="Пользователи, которым рецензия показалась полезной.",
                related_name="liked_reviews",
                to=settings.AUTH_USER_MODEL,
                verbose_name="Лайки",
            ),
        ),
    ]
