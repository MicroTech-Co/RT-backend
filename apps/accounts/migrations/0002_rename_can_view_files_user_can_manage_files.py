from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.RenameField(
            model_name='user',
            old_name='can_view_files',
            new_name='can_manage_files',
        ),
        migrations.AlterField(
            model_name='user',
            name='can_manage_files',
            field=models.BooleanField(
                default=False,
                help_text='Yes/No switch for every company: view, upload and move files to the trash. Admins always can.',
                verbose_name='can manage company files',
            ),
        ),
    ]
