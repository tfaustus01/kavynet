from django.db import migrations


ROLE_PERMISSIONS = {
    'Accountant': {
        'financialrecord': (
            'view_financialrecord',
            'add_financialrecord',
            'change_financialrecord',
        ),
    },
    'Secretary': {
        'financialrecord': ('view_financialrecord',),
    },
    'MD': {
        'announcement': (
            'view_announcement',
            'add_announcement',
            'change_announcement',
        ),
    },
    'VC': {
        'announcement': (
            'view_announcement',
            'add_announcement',
            'change_announcement',
        ),
    },
    'IT Technician': {
        'announcement': (
            'view_announcement',
            'add_announcement',
            'change_announcement',
        ),
        'staffmember': (
            'view_staffmember',
            'add_staffmember',
            'change_staffmember',
        ),
    },
}


def create_staff_role_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    database = schema_editor.connection.alias

    for role, model_permissions in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.using(database).get_or_create(name=role)
        for model_name, codenames in model_permissions.items():
            content_type, _ = ContentType.objects.using(database).get_or_create(
                app_label='website',
                model=model_name,
            )
            permissions = []
            for codename in codenames:
                permission, _ = Permission.objects.using(database).get_or_create(
                    content_type=content_type,
                    codename=codename,
                    defaults={'name': codename.replace('_', ' ').capitalize()},
                )
                permissions.append(permission)
            group.permissions.add(*permissions)


class Migration(migrations.Migration):

    dependencies = [
        ('contenttypes', '0002_remove_content_type_name'),
        ('auth', '0012_alter_user_first_name_max_length'),
        ('website', '0014_memberprofile_company_position_financialrecord'),
    ]

    operations = [
        migrations.RunPython(create_staff_role_groups, migrations.RunPython.noop),
    ]
