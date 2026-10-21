import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('portfolio', '0003_work_services'),
    ]

    operations = [
        migrations.AddField(
            model_name='work',
            name='social_media_platforms',
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(
                    choices=[
                        ('facebook', 'Facebook'), ('instagram', 'Instagram'), ('x', 'X (Twitter)'),
                        ('tiktok', 'TikTok'), ('snapchat', 'Snapchat'), ('youtube', 'YouTube'),
                        ('linkedin', 'LinkedIn'), ('threads', 'Threads'), ('pinterest', 'Pinterest'),
                        ('whatsapp', 'WhatsApp'), ('telegram', 'Telegram'),
                    ],
                    max_length=20,
                ),
                blank=True,
                default=list,
                size=None,
            ),
        ),
    ]
