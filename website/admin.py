from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib import messages
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .models import (
    Announcement,
    Conversation,
    FinancialRecord,
    MemberProfile,
    Message,
    StaffMember,
)
from .forms import StaffLoginForm
from .registration_services import (
    approve_pending_registrations,
    reject_pending_registrations,
)


User = get_user_model()


@admin.action(
    description=_('Approve selected pending registrations'),
    permissions=['change'],
)
def approve_registrations(modeladmin, request, queryset):
    approved_count, failed_emails = approve_pending_registrations(queryset)

    modeladmin.message_user(
        request,
        _('%(count)s registration(s) approved.') % {'count': approved_count},
    )
    if failed_emails:
        modeladmin.message_user(
            request,
            _('Approval email could not be sent to: %(emails)s') % {
                'emails': ', '.join(str(email) for email in failed_emails),
            },
            level=messages.ERROR,
        )


@admin.action(
    description=_('Reject selected pending registrations'),
    permissions=['change'],
)
def reject_registrations(modeladmin, request, queryset):
    rejected_count = reject_pending_registrations(queryset)
    modeladmin.message_user(
        request,
        _('%(count)s registration(s) rejected.') % {'count': rejected_count},
    )


class RegistrationStatusFilter(SimpleListFilter):
    title = _('registration status')
    parameter_name = 'registration_status'

    def lookups(self, request, model_admin):
        return (
            ('pending', _('Pending approval')),
            ('approved', _('Approved')),
            ('rejected', _('Rejected')),
        )

    def queryset(self, request, queryset):
        if self.value() == 'pending':
            return queryset.filter(
                member_profile__registration_status=MemberProfile.RegistrationStatus.PENDING,
            )
        if self.value() == 'approved':
            return queryset.filter(
                member_profile__registration_status=MemberProfile.RegistrationStatus.APPROVED,
            )
        if self.value() == 'rejected':
            return queryset.filter(
                member_profile__registration_status=MemberProfile.RegistrationStatus.REJECTED,
            )
        return queryset


class MemberProfileInline(admin.StackedInline):
    model = MemberProfile
    fields = (
        'member_id',
        'sex',
        'date_of_birth',
        'company_position',
        'phone_number',
        'country',
        'province',
        'district',
        'sector',
        'cell',
        'village',
        'photo',
        'created_at',
    )
    readonly_fields = ('created_at',)
    extra = 0
    can_delete = False


admin.site.site_header = _('KAVY Administration')
admin.site.site_title = _('KAVY Admin')
admin.site.index_title = _('Manage website content and registrations')
admin.site.login_form = StaffLoginForm
admin.site.unregister(User)


@admin.register(User)
class RegisteredUserAdmin(UserAdmin):
    list_display = (
        'member_photo_preview',
        'member_name',
        'member_id',
        'email',
        'member_phone',
        'registration_status',
        'date_joined',
    )
    list_display_links = ('member_name',)
    list_filter = (RegistrationStatusFilter, 'is_staff', 'is_superuser')
    search_fields = (
        'username',
        'email',
        'first_name',
        'last_name',
        'member_profile__member_id',
        'member_profile__phone_number',
    )
    actions = (approve_registrations, reject_registrations)
    ordering = ('-date_joined',)
    inlines = (MemberProfileInline,)

    @admin.display(description=_('Member'), ordering='last_name')
    def member_name(self, obj):
        return obj.get_full_name() or obj.username

    @admin.display(description=_('Member number'))
    def member_id(self, obj):
        profile = getattr(obj, 'member_profile', None)
        return profile.member_id if profile and profile.member_id else '—'

    @admin.display(description=_('Phone'))
    def member_phone(self, obj):
        profile = getattr(obj, 'member_profile', None)
        return profile.phone_number if profile else '—'

    @admin.display(description=_('Photo'))
    def member_photo_preview(self, obj):
        profile = getattr(obj, 'member_profile', None)
        if profile is None or not profile.photo:
            return _('No photo')
        return format_html(
            '<img src="{}" alt="{}" style="width: 48px; height: 48px; object-fit: cover; border-radius: 50%;">',
            profile.photo.url,
            obj.get_full_name(),
        )

    @admin.display(description=_('Status'), ordering='member_profile__registration_status')
    def registration_status(self, obj):
        profile = getattr(obj, 'member_profile', None)
        if profile is None:
            return _('Admin / system account')
        return format_html(
            '<span class="member-status-badge member-status-{}">{}</span>',
            profile.registration_status,
            profile.get_registration_status_display(),
        )


@admin.action(
    description=_('Publish selected announcements'),
    permissions=['change'],
)
def publish_announcements(modeladmin, request, queryset):
    queryset.update(is_published=True)


@admin.action(
    description=_('Unpublish selected announcements'),
    permissions=['change'],
)
def unpublish_announcements(modeladmin, request, queryset):
    queryset.update(is_published=False)


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'published_at', 'is_published', 'updated_at')
    list_editable = ('is_published',)
    list_filter = ('is_published', 'published_at')
    search_fields = ('title', 'message')
    date_hierarchy = 'published_at'
    readonly_fields = ('created_at', 'updated_at')
    fields = ('title', 'message', 'published_at', 'is_published', 'created_at', 'updated_at')
    actions = (publish_announcements, unpublish_announcements)


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ('pk', 'created_at', 'updated_at')
    filter_horizontal = ('participants',)
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('sender', 'conversation', 'created_at', 'read_at', 'voice_message')
    list_filter = ('created_at', 'read_at')
    search_fields = ('body', 'sender__email', 'sender__first_name', 'sender__last_name')
    readonly_fields = ('created_at', 'read_at')


@admin.register(FinancialRecord)
class FinancialRecordAdmin(admin.ModelAdmin):
    list_display = ('date', 'record_type', 'category', 'amount', 'created_by')
    list_filter = ('record_type', 'category', 'date')
    search_fields = ('category', 'description', 'created_by__email')
    readonly_fields = ('created_by', 'created_at', 'updated_at')
    fields = (
        'date',
        'record_type',
        'category',
        'amount',
        'description',
        'created_by',
        'created_at',
        'updated_at',
    )

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(StaffMember)
class StaffMemberAdmin(admin.ModelAdmin):
    list_display = ('photo_preview', 'name', 'position', 'email', 'is_active', 'sort_order')
    list_editable = ('is_active', 'sort_order')
    list_filter = ('is_active',)
    search_fields = ('name', 'position', 'email', 'whatsapp_number')
    fields = ('name', 'position', 'email', 'whatsapp_number', 'photo', 'sort_order', 'is_active')

    @admin.display(description=_('Photo'))
    def photo_preview(self, obj):
        if not obj.photo:
            return 'No photo uploaded'
        return format_html(
            '<img src="{}" alt="{}" style="width: 56px; height: 56px; object-fit: cover; border-radius: 50%;">',
            obj.photo.url,
            obj.name,
        )
