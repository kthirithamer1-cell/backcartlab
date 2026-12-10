from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("loyalty", "0004_points_loyalty_rls"),
    ]

    operations = [
        migrations.AddField(
            model_name="loyaltyprogram",
            name="points_per_follow",
            field=models.PositiveSmallIntegerField(default=10),
        ),
        migrations.AddField(
            model_name="loyaltyprogram",
            name="points_per_google_review",
            field=models.PositiveSmallIntegerField(default=15),
        ),
        migrations.AlterField(
            model_name="pointstransaction",
            name="kind",
            field=models.CharField(
                choices=[
                    ("visit", "Visit"),
                    ("purchase", "Purchase"),
                    ("referral", "Referral"),
                    ("follow", "Follow réseau"),
                    ("google_review", "Avis Google Maps"),
                    ("survey", "Survey"),
                    ("event", "Event"),
                    ("redeem", "Redeem"),
                    ("expiry", "Expiry"),
                ],
                max_length=20,
            ),
        ),
    ]
