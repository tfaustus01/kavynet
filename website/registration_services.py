import smtplib

from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext_lazy as _

from .models import MemberNumberCounter, MemberProfile


def approve_pending_registrations(users):
    approved_profiles = []
    with transaction.atomic():
        pending_profiles = MemberProfile.objects.filter(
            user__in=users,
            user__is_active=False,
            user__is_staff=False,
            user__is_superuser=False,
            registration_status=MemberProfile.RegistrationStatus.PENDING,
        ).select_related('user').select_for_update().order_by('pk')

        for profile in pending_profiles:
            updated = MemberNumberCounter.objects.filter(pk=1).update(
                last_number=F('last_number') + 1,
            )
            if updated != 1:
                raise RuntimeError('The member number counter is missing.')
            counter = MemberNumberCounter.objects.get(pk=1)
            if counter.last_number > 2026999999:
                raise RuntimeError('The available 2026 member numbers have been exhausted.')

            profile.member_id = str(counter.last_number)
            profile.registration_status = MemberProfile.RegistrationStatus.APPROVED
            profile.approval_email_sent = False
            profile.save(update_fields=(
                'member_id',
                'registration_status',
                'approval_email_sent',
            ))
            get_user_model().objects.filter(pk=profile.user_id).update(is_active=True)
            approved_profiles.append((
                profile.pk,
                profile.user.email,
                profile.member_id,
                profile.user.get_full_name() or profile.user.email,
            ))

    failed_emails = []
    for profile_id, email, member_number, name in approved_profiles:
        if not email:
            failed_emails.append(_('Member %(number)s has no email address.') % {
                'number': member_number,
            })
            continue
        message = _(
            'Hello %(name)s,\n\n'
            'Your KAVY membership registration has been approved.\n'
            'Your member number is %(number)s.\n\n'
            'You can now sign in and download your member card.'
        ) % {'name': name, 'number': member_number}
        try:
            sent_count = send_mail(
                _('Your KAVY membership is approved'),
                message,
                None,
                [email],
                fail_silently=False,
            )
        except (OSError, smtplib.SMTPException):
            failed_emails.append(email)
            continue
        if sent_count == 1:
            MemberProfile.objects.filter(pk=profile_id).update(approval_email_sent=True)
        else:
            failed_emails.append(email)

    return len(approved_profiles), failed_emails


def reject_pending_registrations(users):
    with transaction.atomic():
        pending_profiles = MemberProfile.objects.filter(
            user__in=users,
            user__is_active=False,
            user__is_staff=False,
            user__is_superuser=False,
            registration_status=MemberProfile.RegistrationStatus.PENDING,
        ).select_for_update()
        user_ids = list(pending_profiles.values_list('user_id', flat=True))
        rejected_count = pending_profiles.update(
            registration_status=MemberProfile.RegistrationStatus.REJECTED,
        )
        get_user_model().objects.filter(pk__in=user_ids).update(is_active=False)
    return rejected_count
