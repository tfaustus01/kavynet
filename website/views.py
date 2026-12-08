import logging
from decimal import Decimal

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.cache import cache
from django.contrib.staticfiles import finders
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import get_language, gettext_lazy as _, override
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .forms import AdminProfileForm, RegistrationForm
from .models import (
    AdminProfile,
    Announcement,
    CallSession,
    CallSignal,
    Conversation,
    FinancialRecord,
    MemberProfile,
    Message,
    MessageReaction,
    StaffMember,
)
from .roles import (
    ACCOUNTANT,
    EXECUTIVE_ROLES,
    FINANCIAL_REPORT_ROLES,
    IT_TECHNICIAN,
    MANAGING_DIRECTOR,
    SECRETARY,
    STAFF_ROLES,
    VICE_CHAIR,
    has_staff_role,
)
from .registration_services import (
    approve_pending_registrations,
    reject_pending_registrations,
)


REGISTRATION_USER_SESSION_KEY = 'registration_status_user_id'
logger = logging.getLogger(__name__)


def _registration_user(request):
    User = get_user_model()
    if request.user.is_authenticated:
        return User.objects.filter(
            pk=request.user.pk,
            member_profile__isnull=False,
        ).select_related('member_profile').first()

    user_id = request.session.get(REGISTRATION_USER_SESSION_KEY)
    if user_id is None:
        return None
    user = User.objects.filter(
        pk=user_id,
        member_profile__isnull=False,
    ).select_related('member_profile').first()
    if user is None:
        request.session.pop(REGISTRATION_USER_SESSION_KEY, None)
    return user


def _registration_status(request):
    user = _registration_user(request)
    if user is None:
        return None
    return user.member_profile.registration_status


ABOUT_SECTIONS = {
    'our-story': {
        'title': _('Our Story'),
        'eyebrow': _('OUR STORY'),
        'heading': _('Building opportunity through agriculture'),
        'body': _('Our story is the work we are building in Kirehe: a youth-led network bringing people together around crop production, poultry farming and agricultural technology. Our 2027–2029 business plan focuses on productive farming, youth employment, value addition and stronger links to local markets.'),
    },
    'vision-mission': {
        'title': _('Vision & Mission'),
        'eyebrow': _('OUR PURPOSE'),
        'heading': _('Vision and Mission'),
        'items': (
            {
                'title': _('Our Vision'),
                'text': _('A productive and sustainable agricultural economy where young people can build livelihoods and communities can access quality food.'),
            },
            {
                'title': _('Our Mission'),
                'text': _('We organize young people to grow crops and poultry, use modern irrigation and agricultural drone technology, add value to products and serve local markets.'),
            },
        ),
    },
    'our-values': {
        'title': _('Our Values'),
        'eyebrow': _('WHAT GUIDES US'),
        'heading': _('Our Values'),
        'body': _('These principles guide how we work with young people, grow food and adopt agricultural technology.'),
        'items': (
            {
                'title': _('Youth Empowerment'),
                'text': _('Create meaningful opportunities for young people through productive agriculture.'),
            },
            {
                'title': _('Teamwork'),
                'text': _('Work together and share knowledge to reach common goals.'),
            },
            {
                'title': _('Innovation'),
                'text': _('Apply useful agricultural technology and improve how we produce.'),
            },
            {
                'title': _('Sustainability'),
                'text': _('Use land and water responsibly while building long-term productivity.'),
            },
        ),
    },
    'our-team': {
        'title': _('Our Team'),
        'eyebrow': _('OUR PEOPLE'),
        'heading': _('A youth-led team growing together'),
        'body': _('Our network brings together 100 youth members working toward shared goals in crop production, poultry farming and agricultural technology.'),
    },
    'offices': {
        'title': _('Offices'),
        'eyebrow': _('WHERE WE WORK'),
        'heading': _('Our Offices and Operations'),
        'body': _('Rebero, Muganza, Gatore, Kirehe District, Eastern Province, Rwanda'),
    },
    'policies-guidelines': {
        'title': _('Policies and Guidelines'),
        'eyebrow': _('HOW WE WORK'),
        'heading': _('Policies and Guidelines'),
        'body': _('Our operating guidelines emphasize responsible use of land and water, safe food production and handling, appropriate use of agricultural technology, and respectful participation by young people and the wider community.'),
    },
}


def home(request):
    return render(request, 'website/home.html')


def about(request):
    return render(request, 'website/about.html')


def about_section(request, section_slug):
    section = ABOUT_SECTIONS.get(section_slug)
    if section is None:
        raise Http404('About section not found')
    return render(request, 'website/about_detail.html', {'section': section})


def activities(request):
    return render(request, 'website/activities.html')


def technology(request):
    return render(request, 'website/technology.html')


def impact(request):
    return render(request, 'website/impact.html')


def contact(request):
    return render(request, 'website/contact.html')


def _approved_member_profile(user):
    profile = getattr(user, 'member_profile', None)
    if (
        user.is_authenticated
        and user.is_active
        and not user.is_staff
        and profile is not None
        and profile.registration_status == MemberProfile.RegistrationStatus.APPROVED
    ):
        return profile
    return None


def _chat_participant_profile(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_staff:
        return 'staff'
    return _approved_member_profile(user)


def _chat_participant_queryset(User):
    return User.objects.filter(is_active=True).filter(
        Q(is_staff=True)
        | Q(member_profile__registration_status=MemberProfile.RegistrationStatus.APPROVED)
    ).select_related('member_profile')


@login_required(login_url='login')
def member_chat(request):
    if _chat_participant_profile(request.user) is None:
        return redirect('register')

    User = get_user_model()
    approved_members = _chat_participant_queryset(User).exclude(pk=request.user.pk).order_by(
        'first_name', 'last_name', 'email'
    )

    conversations = (
        Conversation.objects.filter(participants=request.user)
        .prefetch_related('participants', 'messages')
        .distinct()
    )
    conversation_rows = []
    for conversation in conversations:
        target = conversation.participants.exclude(pk=request.user.pk).first()
        if target is None:
            continue
        if _chat_participant_profile(target) is None:
            continue
        last_message = conversation.messages.order_by('-created_at', '-id').first()
        unread_count = conversation.messages.filter(
            sender=target,
            read_at__isnull=True,
        ).count()
        conversation_rows.append({
            'conversation': conversation,
            'target': target,
            'last_message': last_message,
            'unread_count': unread_count,
        })

    return render(request, 'website/member_chat.html', {
        'approved_members': approved_members,
        'conversation_rows': conversation_rows,
        'active_conversation': None,
        'active_target': None,
    })


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
def member_chat_thread(request, user_id):
    if _chat_participant_profile(request.user) is None:
        return redirect('register')

    User = get_user_model()
    target = get_object_or_404(
        _chat_participant_queryset(User),
        pk=user_id,
    )
    if target.pk == request.user.pk:
        raise Http404('A member cannot start a chat with themselves.')

    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=target)
        .distinct()
        .first()
    )
    if conversation is None:
        conversation = Conversation.objects.create()
        conversation.participants.add(request.user, target)

    if request.method == 'POST':
        body = request.POST.get('message', '').strip()
        voice_message = request.FILES.get('voice_message')
        attachment = request.FILES.get('attachment')
        reply_to_id = request.POST.get('reply_to')
        reply_to = None
        if reply_to_id:
            reply_to = conversation.messages.filter(pk=reply_to_id).first()
        if voice_message:
            if voice_message.size > 10 * 1024 * 1024:
                messages.error(request, _('Voice messages must be 10 MB or smaller.'))
                return redirect('member_chat_thread', user_id=target.pk)
            if not (voice_message.content_type or '').startswith('audio/'):
                messages.error(request, _('Please upload a valid audio voice message.'))
                return redirect('member_chat_thread', user_id=target.pk)
        if attachment:
            if attachment.size > 20 * 1024 * 1024:
                messages.error(request, _('Attachments must be 20 MB or smaller.'))
                return redirect('member_chat_thread', user_id=target.pk)
        if body or voice_message or attachment:
            Message.objects.create(
                conversation=conversation,
                sender=request.user,
                body=body[:5000],
                voice_message=voice_message,
                attachment=attachment,
                reply_to=reply_to,
            )
            conversation.save(update_fields=['updated_at'])
        return redirect('member_chat_thread', user_id=target.pk)

    conversation.messages.filter(
        sender=target,
        read_at__isnull=True,
    ).update(read_at=timezone.now())

    approved_members = _chat_participant_queryset(User).exclude(pk=request.user.pk).order_by(
        'first_name', 'last_name', 'email'
    )

    conversations = (
        Conversation.objects.filter(participants=request.user)
        .prefetch_related('participants', 'messages')
        .distinct()
    )
    conversation_rows = []
    for conversation_row in conversations:
        conversation_target = conversation_row.participants.exclude(pk=request.user.pk).first()
        if conversation_target is None or _chat_participant_profile(conversation_target) is None:
            continue
        conversation_rows.append({
            'conversation': conversation_row,
            'target': conversation_target,
            'last_message': conversation_row.messages.order_by('-created_at', '-id').first(),
            'unread_count': conversation_row.messages.filter(
                sender=conversation_target,
                read_at__isnull=True,
            ).count(),
        })

    return render(request, 'website/member_chat.html', {
        'approved_members': approved_members,
        'conversation_rows': conversation_rows,
        'active_conversation': conversation,
        'active_target': target,
        'chat_messages': conversation.messages.select_related('sender').all(),
    })


@login_required(login_url='login')
@require_GET
def member_chat_updates(request, user_id):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied

    User = get_user_model()
    target = get_object_or_404(
        _chat_participant_queryset(User),
        pk=user_id,
    )
    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=target)
        .distinct()
        .first()
    )
    if conversation is None:
        return JsonResponse({'messages': []})

    conversation.messages.filter(
        sender=target,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    payload = []
    for message in conversation.messages.select_related(
        'sender', 'reply_to', 'reply_to__sender'
    ).prefetch_related('reactions').all():
        payload.append({
            'id': message.pk,
            'body': '' if message.deleted_at else message.body,
            'deleted': bool(message.deleted_at),
            'edited': bool(message.edited_at),
            'voice_url': message.voice_message.url if message.voice_message and not message.deleted_at else '',
            'attachment_url': message.attachment.url if message.attachment and not message.deleted_at else '',
            'attachment_name': message.attachment.name.rsplit('/', 1)[-1] if message.attachment and not message.deleted_at else '',
            'reply_to': (
                {
                    'id': message.reply_to_id,
                    'body': message.reply_to.body,
                    'sender_name': message.reply_to.sender.get_full_name() or message.reply_to.sender.email,
                }
                if message.reply_to_id and message.reply_to and not message.deleted_at
                else None
            ),
            'reactions': list(message.reactions.values_list('emoji', flat=True)),
            'sender_name': message.sender.get_full_name() or message.sender.email,
            'is_mine': message.sender_id == request.user.pk,
            'created_at': timezone.localtime(message.created_at).strftime('%H:%M'),
        })
    cache.set(f'chat-presence-{request.user.pk}', timezone.now().isoformat(), timeout=15)
    target_present = cache.get(f'chat-presence-{target.pk}')
    target_typing = bool(cache.get(f'chat-typing-{target.pk}-{request.user.pk}'))
    incoming_call = CallSession.objects.filter(
        conversation__participants=request.user,
        callee=request.user,
        caller=target,
        status__in=(CallSession.Status.RINGING, CallSession.Status.ACTIVE),
    ).order_by('-created_at').first()
    return JsonResponse({
        'messages': payload,
        'typing': target_typing,
        'online': bool(target_present),
        'incoming_call': (
            {
                'call_id': incoming_call.pk,
                'call_type': incoming_call.call_type,
                'status': incoming_call.status,
                'caller_name': target.get_full_name() or target.email,
            }
            if incoming_call
            else None
        ),
    })


@login_required(login_url='login')
@require_POST
def member_chat_typing(request, user_id):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    target = get_object_or_404(_chat_participant_queryset(get_user_model()), pk=user_id)
    cache.set(f'chat-typing-{request.user.pk}-{target.pk}', True, timeout=4)
    return JsonResponse({'ok': True})


@login_required(login_url='login')
@require_POST
def member_chat_reaction(request, message_id):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    message = get_object_or_404(Message, pk=message_id)
    if not message.conversation.participants.filter(pk=request.user.pk).exists():
        raise PermissionDenied
    emoji = request.POST.get('emoji', '').strip()[:16]
    allowed = {'👍', '❤️', '😂', '😮', '😢', '🎉'}
    if emoji not in allowed:
        return JsonResponse({'ok': False, 'error': 'Unsupported reaction.'}, status=400)
    reaction, created = MessageReaction.objects.get_or_create(
        message=message,
        user=request.user,
        emoji=emoji,
    )
    if not created:
        reaction.delete()
    return JsonResponse({'ok': True})


@login_required(login_url='login')
@require_http_methods(['POST'])
def member_chat_edit(request, message_id):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    message = get_object_or_404(Message, pk=message_id, sender=request.user)
    body = request.POST.get('message', '').strip()
    if not body:
        return JsonResponse({'ok': False, 'error': 'Message cannot be empty.'}, status=400)
    message.body = body[:5000]
    message.edited_at = timezone.now()
    message.save(update_fields=['body', 'edited_at'])
    return JsonResponse({'ok': True})


@login_required(login_url='login')
@require_POST
def member_chat_delete(request, message_id):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    message = get_object_or_404(Message, pk=message_id, sender=request.user)
    message.deleted_at = timezone.now()
    message.save(update_fields=['deleted_at'])
    return JsonResponse({'ok': True})


@login_required(login_url='login')
@require_GET
def member_chat_search(request):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'results': []})
    messages = (
        Message.objects.filter(
            conversation__participants=request.user,
            deleted_at__isnull=True,
            body__icontains=query,
        )
        .select_related('conversation', 'sender')
        .order_by('-created_at')[:30]
    )
    results = []
    for message in messages:
        target = message.conversation.participants.exclude(pk=request.user.pk).first()
        results.append({
            'message_id': message.pk,
            'conversation_user_id': target.pk if target else None,
            'sender_name': message.sender.get_full_name() or message.sender.email,
            'body': message.body[:180],
            'created_at': timezone.localtime(message.created_at).strftime('%d/%m/%Y %H:%M'),
        })
    return JsonResponse({'results': results})


@login_required(login_url='login')
@require_POST
def member_chat_call_start(request, user_id):
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    target = get_object_or_404(_chat_participant_queryset(get_user_model()), pk=user_id)
    if target.pk == request.user.pk:
        return JsonResponse({'ok': False, 'error': 'Cannot call yourself.'}, status=400)

    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=target)
        .distinct()
        .first()
    )
    if conversation is None:
        conversation = Conversation.objects.create()
        conversation.participants.add(request.user, target)

    active_call = CallSession.objects.filter(
        conversation=conversation,
        status__in=(CallSession.Status.RINGING, CallSession.Status.ACTIVE),
    ).first()
    if active_call:
        return JsonResponse({'ok': True, 'call_id': active_call.pk, 'status': active_call.status})

    call_type = request.POST.get('call_type', 'voice')
    if call_type not in ('voice', 'video'):
        return JsonResponse({'ok': False, 'error': 'Unsupported call type.'}, status=400)
    call = CallSession.objects.create(
        conversation=conversation,
        caller=request.user,
        callee=target,
        call_type=call_type,
        status=CallSession.Status.RINGING,
    )
    return JsonResponse({'ok': True, 'call_id': call.pk, 'status': call.status})


@login_required(login_url='login')
@require_GET
def member_chat_call_status(request, call_id):
    call = get_object_or_404(CallSession, pk=call_id)
    if request.user.pk not in (call.caller_id, call.callee_id):
        raise PermissionDenied
    if _chat_participant_profile(request.user) is None:
        raise PermissionDenied
    return JsonResponse({
        'ok': True,
        'call_id': call.pk,
        'call_type': call.call_type,
        'status': call.status,
        'caller_id': call.caller_id,
        'callee_id': call.callee_id,
        'is_caller': call.caller_id == request.user.pk,
    })


@login_required(login_url='login')
@require_POST
def member_chat_call_answer(request, call_id):
    call = get_object_or_404(CallSession, pk=call_id, callee=request.user)
    if call.status == CallSession.Status.RINGING:
        call.status = CallSession.Status.ACTIVE
        call.answered_at = timezone.now()
        call.save(update_fields=['status', 'answered_at'])
    return JsonResponse({'ok': True, 'status': call.status})


@login_required(login_url='login')
@require_POST
def member_chat_call_end(request, call_id):
    call = get_object_or_404(CallSession, pk=call_id)
    if request.user.pk not in (call.caller_id, call.callee_id):
        raise PermissionDenied
    if call.status not in (CallSession.Status.ENDED, CallSession.Status.DECLINED):
        call.status = CallSession.Status.DECLINED if call.status == CallSession.Status.RINGING else CallSession.Status.ENDED
        call.ended_at = timezone.now()
        call.save(update_fields=['status', 'ended_at'])
    return JsonResponse({'ok': True, 'status': call.status})


@login_required(login_url='login')
@require_POST
def member_chat_call_signal(request, call_id):
    call = get_object_or_404(CallSession, pk=call_id)
    if request.user.pk not in (call.caller_id, call.callee_id):
        raise PermissionDenied
    kind = request.POST.get('kind', '').strip()[:20]
    payload_text = request.POST.get('payload', '').strip()
    if kind not in ('offer', 'answer', 'ice', 'mute', 'camera'):
        return JsonResponse({'ok': False, 'error': 'Unsupported call signal.'}, status=400)
    import json
    try:
        payload = json.loads(payload_text) if payload_text else {}
    except json.JSONDecodeError:
        payload = {'text': payload_text}
    CallSignal.objects.create(call=call, sender=request.user, kind=kind, payload=payload)
    return JsonResponse({'ok': True})


@login_required(login_url='login')
@require_GET
def member_chat_call_signals(request, call_id):
    call = get_object_or_404(CallSession, pk=call_id)
    if request.user.pk not in (call.caller_id, call.callee_id):
        raise PermissionDenied
    since_id = int(request.GET.get('since', '0') or 0)
    signals = call.signals.filter(pk__gt=since_id).exclude(sender=request.user).values(
        'id', 'kind', 'payload', 'created_at'
    )
    return JsonResponse({'signals': list(signals), 'status': call.status})


@staff_member_required
def admin_profile(request):
    profile = AdminProfile.objects.get_or_create(user=request.user)[0]
    if request.method == 'POST':
        form = AdminProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, _('Profile photo updated.'))
            return redirect('admin_profile')
    else:
        form = AdminProfileForm(instance=profile)

    context = admin.site.each_context(request)
    context.update({
        'form': form,
        'profile': profile,
        'title': _('Admin profile'),
    })
    return render(request, 'admin/profile.html', context)


def register(request):
    member = _registration_user(request)
    if member is not None:
        return render(
            request,
            'website/register.html',
            {
                'registration_status': member.member_profile.registration_status,
                'member': member,
                'member_profile': member.member_profile,
            },
        )

    if request.method == 'POST':
        form = RegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
            request.session[REGISTRATION_USER_SESSION_KEY] = user.pk
            return redirect('register')
    else:
        form = RegistrationForm()
    return render(request, 'website/register.html', {'form': form})


@require_GET
def registration_status(request):
    return JsonResponse({'status': _registration_status(request) or 'none'})


def registration_pending(request):
    return redirect('register')


def _financial_summary():
    totals = FinancialRecord.objects.aggregate(
        income=Sum(
            'amount',
            filter=Q(record_type=FinancialRecord.RecordType.INCOME),
        ),
        expenses=Sum(
            'amount',
            filter=Q(record_type=FinancialRecord.RecordType.EXPENSE),
        ),
    )
    income = totals['income'] or Decimal('0')
    expenses = totals['expenses'] or Decimal('0')
    return {
        'income': income,
        'expenses': expenses,
        'net': income - expenses,
    }


def _has_any_role(user, roles):
    return user.is_superuser or any(has_staff_role(user, role) for role in roles)


@login_required(login_url='staff_login')
def staff_dashboard(request):
    if not request.user.is_staff or not _has_any_role(request.user, STAFF_ROLES):
        raise PermissionDenied

    can_view_performance = has_staff_role(
        request.user,
        MANAGING_DIRECTOR,
        VICE_CHAIR,
    )
    can_view_members = has_staff_role(request.user, SECRETARY)
    can_view_financials = _has_any_role(request.user, FINANCIAL_REPORT_ROLES)
    member_counts = {}
    if can_view_performance or can_view_members:
        member_counts = MemberProfile.objects.aggregate(
            total=Count('pk'),
            approved=Count(
                'pk',
                filter=Q(registration_status=MemberProfile.RegistrationStatus.APPROVED),
            ),
            pending=Count(
                'pk',
                filter=Q(registration_status=MemberProfile.RegistrationStatus.PENDING),
            ),
        )
    roles = list(STAFF_ROLES) if request.user.is_superuser else list(
        request.user.groups.filter(name__in=STAFF_ROLES).values_list('name', flat=True)
    )
    return render(
        request,
        'website/staff_dashboard.html',
        {
            'roles': roles,
            'can_view_financials': can_view_financials,
            'can_view_members': can_view_members,
            'can_view_performance': can_view_performance,
            'can_view_system': has_staff_role(request.user, IT_TECHNICIAN),
            'member_counts': member_counts,
            'financial_summary': (
                _financial_summary() if can_view_financials else {}
            ),
        },
    )


@login_required(login_url='staff_login')
def staff_financial_reports(request):
    if not has_staff_role(request.user, *FINANCIAL_REPORT_ROLES):
        raise PermissionDenied
    can_view_records = has_staff_role(request.user, ACCOUNTANT, SECRETARY)
    return render(
        request,
        'website/staff_financial_reports.html',
        {
            'summary': _financial_summary(),
            'records': (
                FinancialRecord.objects.select_related('created_by').all()
                if can_view_records
                else ()
            ),
            'can_view_records': can_view_records,
            'can_manage_records': has_staff_role(request.user, ACCOUNTANT),
        },
    )


@login_required(login_url='staff_login')
def staff_member_directory(request):
    if not has_staff_role(request.user, SECRETARY):
        raise PermissionDenied
    members = MemberProfile.objects.select_related('user').all()
    return render(request, 'website/staff_member_directory.html', {'members': members})


@login_required(login_url='staff_login')
def staff_pending_registrations(request):
    if not has_staff_role(request.user, *EXECUTIVE_ROLES):
        raise PermissionDenied
    pending_members = MemberProfile.objects.filter(
        registration_status=MemberProfile.RegistrationStatus.PENDING,
    ).select_related('user')
    return render(
        request,
        'website/staff_pending_registrations.html',
        {'members': pending_members},
    )


@login_required(login_url='staff_login')
@require_POST
def staff_registration_decision(request, user_id, decision):
    if not has_staff_role(request.user, *EXECUTIVE_ROLES):
        raise PermissionDenied
    if decision not in ('approve', 'reject'):
        raise Http404('Registration action not found.')

    users = get_user_model().objects.filter(pk=user_id)
    if decision == 'approve':
        approved_count, failed_emails = approve_pending_registrations(users)
        if approved_count:
            messages.success(request, _('Member registration approved.'))
        else:
            messages.error(request, _('This registration is no longer pending.'))
        if failed_emails:
            messages.error(
                request,
                _('Approval email could not be sent to: %(emails)s')
                % {'emails': ', '.join(str(email) for email in failed_emails)},
            )
    else:
        rejected_count = reject_pending_registrations(users)
        if rejected_count:
            messages.success(request, _('Member registration rejected.'))
        else:
            messages.error(request, _('This registration is no longer pending.'))
    return redirect('staff_pending_registrations')


@login_required(login_url='staff_login')
def staff_system_health(request):
    if not has_staff_role(request.user, IT_TECHNICIAN):
        raise PermissionDenied
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            database_ok = cursor.fetchone()[0] == 1
    except DatabaseError:
        logger.exception('Staff system-health database check failed.')
        database_ok = False
    return render(
        request,
        'website/staff_system_health.html',
        {
            'database_ok': database_ok,
            'member_count': MemberProfile.objects.count() if database_ok else None,
            'announcement_count': Announcement.objects.count() if database_ok else None,
        },
    )


@require_GET
def member_card_image(request):
    member = _registration_user(request)
    if (
        member is None
        or not member.is_active
        or member.member_profile.registration_status
        != MemberProfile.RegistrationStatus.APPROVED
        or not member.member_profile.member_id
    ):
        raise Http404('Approved member card not found')

    language = request.GET.get('language', get_language())
    if language not in dict(settings.LANGUAGES):
        return HttpResponseBadRequest(_('Unsupported card language.'))

    with override(language):
        return _member_card_image_response(member, language)


def _member_card_image_response(member, language):
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont, ImageOps

    output_scale = 2
    image_width, image_height = 2022, 1275
    pixels_per_mm = image_width / 85.6

    def mm(value):
        return round(value * pixels_per_mm)

    image = Image.new('RGB', (image_width, image_height), '#ffffff')
    draw = ImageDraw.Draw(image)

    def font(size):
        return ImageFont.load_default(size=size * output_scale)

    def draw_fitted_text(
        text,
        x,
        baseline,
        max_width,
        size,
        min_size,
        color,
        truncate=False,
    ):
        text = str(text or '-')
        text_font = font(size)
        while size > min_size and draw.textlength(text, font=text_font) > max_width:
            size -= 1
            text_font = font(size)
        if truncate and draw.textlength(text, font=text_font) > max_width:
            ellipsis = '...'
            while text and draw.textlength(
                f'{text.rstrip()}{ellipsis}',
                font=text_font,
            ) > max_width:
                text = text[:-1]
            text = f'{text.rstrip()}{ellipsis}' if text else ellipsis
        draw.text(
            (x, baseline),
            text,
            font=text_font,
            fill=color,
            anchor='ls',
            stroke_width=output_scale,
            stroke_fill=color,
        )

    def wrap_name(text, text_font, max_width):
        lines = []
        current_line = ''
        for word in (text or '-').split():
            candidate = f'{current_line} {word}'.strip()
            if current_line and draw.textlength(candidate, font=text_font) > max_width:
                lines.append(current_line)
                current_line = word
            else:
                current_line = candidate
        if current_line:
            lines.append(current_line)
        return lines[:2]

    draw.rounded_rectangle(
        (0, 0, image_width - 1, image_height - 1),
        radius=mm(2),
        fill='#1e3a8a',
    )
    draw.rounded_rectangle(
        (mm(1), mm(1), image_width - mm(1), image_height - mm(1)),
        radius=mm(1.5),
        fill='#ffffff',
    )
    header_bounds = (
        mm(1),
        mm(1),
        image_width - mm(1),
        mm(12),
    )
    draw.rounded_rectangle(header_bounds, radius=mm(1.5), fill='#1e3a8a')
    draw.rectangle(
        (
            mm(1),
            mm(10),
            image_width - mm(1),
            mm(12),
        ),
        fill='#1e3a8a',
    )

    logo_path = finders.find('website/images/kavy-logo.jpg')
    if logo_path is None:
        raise FileNotFoundError('The company logo could not be found in static files.')
    logo_size = mm(8)
    with Image.open(logo_path) as logo_file:
        logo = ImageOps.fit(
            ImageOps.exif_transpose(logo_file).convert('RGB'),
            (logo_size, logo_size),
            method=Image.Resampling.LANCZOS,
        )
    logo_mask = Image.new('L', logo.size, 0)
    ImageDraw.Draw(logo_mask).ellipse((0, 0, logo_size - 1, logo_size - 1), fill=255)
    image.paste(logo, (mm(4), mm(2)), logo_mask)

    draw.text(
        (mm(14), mm(5)),
        'KIREHE AGRI VALUE',
        font=font(27),
        fill='#f5bd32',
        anchor='ls',
        stroke_width=output_scale,
        stroke_fill='#f5bd32',
    )
    draw.text(
        (mm(14), mm(8.5)),
        'YOUTH NETWORK LTD',
        font=font(23),
        fill='#ffffff',
        anchor='ls',
        stroke_width=output_scale,
        stroke_fill='#ffffff',
    )
    draw.text(
        (image_width - mm(4), mm(7)),
        str(_('MEMBER CARD')),
        font=font(21),
        fill='#ffffff',
        anchor='rs',
        stroke_width=output_scale,
        stroke_fill='#ffffff',
    )

    photo_x = mm(4)
    photo_y = image_height - mm(6) - mm(31)
    photo_size = (mm(18), mm(31))
    with member.member_profile.photo.open('rb') as photo_file:
        with Image.open(photo_file) as photo_file_image:
            photo = ImageOps.fit(
                ImageOps.exif_transpose(photo_file_image).convert('RGB'),
                photo_size,
                method=Image.Resampling.LANCZOS,
            )
    photo_mask = Image.new('L', photo_size, 0)
    ImageDraw.Draw(photo_mask).ellipse(
        (0, 0, photo_size[0] - 1, photo_size[1] - 1),
        fill=255,
    )
    image.paste(photo, (photo_x, photo_y), photo_mask)
    draw.ellipse(
        (
            photo_x,
            photo_y,
            photo_x + photo_size[0] - 1,
            photo_y + photo_size[1] - 1,
        ),
        outline='#d5e5d6',
        width=mm(0.25),
    )

    text_x = mm(26)
    text_width = mm(55)
    label_color = '#465148'
    value_color = '#18271d'
    draw_fitted_text(
        str(_('Names')).upper(),
        text_x,
        image_height - mm(39),
        text_width,
        21,
        15,
        label_color,
    )
    name_font = font(29)
    for line_index, line in enumerate(
        wrap_name(member.get_full_name(), name_font, text_width)
    ):
        draw_fitted_text(
            line,
            text_x,
            image_height - mm(36) + line_index * mm(2.8),
            text_width,
            29,
            17,
            value_color,
        )

    details = (
        (
            (str(_('Sex')), member.member_profile.get_sex_display() or '-'),
            (
                str(_('Birth date')),
                member.member_profile.date_of_birth.strftime('%d/%m/%Y')
                if member.member_profile.date_of_birth
                else '-',
            ),
        ),
        (
            (str(_('District')), member.member_profile.district or '-'),
            (str(_('Sector')), member.member_profile.sector or '-'),
        ),
        (
            (str(_('Cell')), member.member_profile.cell or '-'),
            (str(_('Village')), member.member_profile.village or '-'),
        ),
        ((str(_('Member number')), member.member_profile.member_id or '-'),),
    )
    column_width = mm(55 / 2 - 2)
    column_gap = mm(4)
    row_bottoms = (30, 24, 18, 12)
    for row_index, row in enumerate(details):
        label_baseline = image_height - mm(row_bottoms[row_index])
        for column_index, (label, value) in enumerate(row):
            x = text_x + column_index * (column_width + column_gap)
            draw_fitted_text(
                label.upper(),
                x,
                label_baseline,
                column_width,
                20,
                14,
                label_color,
            )
            draw_fitted_text(
                value,
                x,
                label_baseline + mm(2.5),
                column_width,
                25,
                15,
                value_color,
            )

    position_baseline = image_height - mm(6)
    draw_fitted_text(
        str(_('Position')).upper(),
        text_x,
        position_baseline,
        text_width,
        20,
        14,
        label_color,
    )
    draw_fitted_text(
        member.member_profile.company_position or '-',
        text_x,
        position_baseline + mm(2.5),
        text_width,
        25,
        15,
        value_color,
        truncate=True,
    )

    image_buffer = BytesIO()
    image.save(image_buffer, format='PNG', dpi=(600, 600), optimize=True)
    response = HttpResponse(image_buffer.getvalue(), content_type='image/png')
    response['Content-Disposition'] = (
        f'attachment; filename="kavy-member-card-{language}.png"'
    )
    return response


def announcements(request):
    published_announcements = Announcement.objects.filter(
        is_published=True,
        published_at__lte=timezone.now(),
    )
    return render(
        request,
        'website/announcements.html',
        {'announcements': published_announcements},
    )


def staff(request):
    staff_members = StaffMember.objects.filter(is_active=True)
    return render(request, 'website/staff.html', {'staff_members': staff_members})