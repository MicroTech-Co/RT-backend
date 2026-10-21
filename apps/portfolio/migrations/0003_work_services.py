from django.db import migrations, models


def copy_service_to_services(apps, schema_editor):
    Work = apps.get_model('portfolio', 'Work')
    for work in Work.objects.exclude(service=None):
        work.services.add(work.service_id)


def copy_services_to_service(apps, schema_editor):
    Work = apps.get_model('portfolio', 'Work')
    for work in Work.objects.all():
        work.service_id = work.services.values_list('pk', flat=True).first()
        work.save(update_fields=['service'])


class Migration(migrations.Migration):

    dependencies = [
        ('content', '0002_contactmessage_services'),
        ('portfolio', '0002_work_duration_unit_work_duration_value'),
    ]

    operations = [
        # A temporary related_name avoids clashing with the old FK's 'works' until it is removed.
        migrations.AddField(
            model_name='work',
            name='services',
            field=models.ManyToManyField(blank=True, related_name='+', to='content.service'),
        ),
        migrations.RunPython(copy_service_to_services, copy_services_to_service),
        migrations.RemoveField(
            model_name='work',
            name='service',
        ),
        migrations.AlterField(
            model_name='work',
            name='services',
            field=models.ManyToManyField(blank=True, related_name='works', to='content.service'),
        ),
    ]
