import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('students', '0062_signuprequest'),
    ]

    operations = [
        migrations.AddField(
            model_name='subject',
            name='is_combined',
            field=models.BooleanField(
                default=False,
                help_text='True when this subject is the sum of two other subjects entered under this name.',
            ),
        ),
        migrations.AddField(
            model_name='subject',
            name='component_first',
            field=models.ForeignKey(
                blank=True,
                help_text='First of the two subjects whose marks are added up (combined subjects only).',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='combined_as_first',
                to='students.subject',
            ),
        ),
        migrations.AddField(
            model_name='subject',
            name='component_second',
            field=models.ForeignKey(
                blank=True,
                help_text='Second of the two subjects whose marks are added up (combined subjects only).',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='combined_as_second',
                to='students.subject',
            ),
        ),
        migrations.AddField(
            model_name='exam',
            name='use_combined_subjects',
            field=models.BooleanField(
                default=False,
                help_text='Combined subjects (two subjects added up under one name) replace their two '
                          'component subjects for this exam. Set when the exam is created, so an '
                          'existing exam keeps the columns it was published with.',
            ),
        ),
    ]
