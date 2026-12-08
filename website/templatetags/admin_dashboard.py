from django import template
from django.db.models import Count, Q

from ..models import AdminProfile, MemberProfile, StaffMember


register = template.Library()


@register.simple_tag
def member_registration_counts():
    counts = MemberProfile.objects.aggregate(
        total=Count('pk'),
        pending=Count(
            'pk',
            filter=Q(
                registration_status=MemberProfile.RegistrationStatus.PENDING,
            ),
        ),
    )
    counts['staff'] = StaffMember.objects.count()
    return counts


@register.simple_tag
def admin_profile_photo_url(user):
    profile = AdminProfile.objects.filter(user_id=user.pk).only('photo').first()
    if profile and profile.photo:
        return profile.photo.url
    return ''
