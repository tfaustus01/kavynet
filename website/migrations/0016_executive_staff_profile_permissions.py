from django.db import migrations


EXECUTIVE_ROLES = ('MD', 'VC')
STAFF_PROFILE_PERMISSIONS = (
    'view_staffmember',
    'add_staffmember',
    'change_staffmember',
)


def grant_staff_profile_permissions(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    database = schema_editor.connection.alias

    content_type, _ = ContentType.objects.using(database).get_or_create(
        app_label='website',
        model='staffmember',
    )
    permissions = []
    for codename in STAFF_PROFILE_PERMISSIONS:
        permission, _ = Permission.objects.using(database).get_or_create(
            content_type=content_type,
            codename=codename,
            defaults={'name': codename.replace('_', ' ').capitalize()},
        )
        permissions.append(permission)

    for role in EXECUTIVE_ROLES:
        group, _ = Group.objects.using(database).get_or_create(name=role)
        group.permissions.add(*permissions)


def revoke_staff_profile_permissions(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    database = schema_editor.connection.alias
    content_type = ContentType.objects.using(database).filter(
        app_label='website',
        model='staffmember',
    ).first()
    if content_type is None:
        return
    permissions = Permission.objects.using(database).filter(
        content_type=content_type,
        codename__in=STAFF_PROFILE_PERMISSIONS,
    )
    for group in Group.objects.using(database).filter(name__in=EXECUTIVE_ROLES):
        group.permissions.remove(*permissions)


class Migration(migrations.Migration):

    dependencies = [
        ('website', '0015_create_staff_role_groups'),
    ]

    operations = [
        migrations.RunPython(
            grant_staff_profile_permissions,
            revoke_staff_profile_permissions,
        ),
    ]
