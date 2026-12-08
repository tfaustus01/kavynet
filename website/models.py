from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, RegexValidator
from decimal import Decimal
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Announcement(models.Model):
    title = models.CharField(_('title'), max_length=200)
    message = models.TextField(_('message'))
    published_at = models.DateTimeField(_('publish date'), default=timezone.now)
    is_published = models.BooleanField(
        _('published'),
        default=False,
        help_text=_('Only published announcements are visible to website visitors.'),
    )
    created_at = models.DateTimeField(_('created'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated'), auto_now=True)

    class Meta:
        ordering = ('-published_at', '-created_at')
        verbose_name = _('announcement')
        verbose_name_plural = _('announcements')

    def __str__(self):
        return self.title


class MemberProfile(models.Model):
    class RegistrationStatus(models.TextChoices):
        PENDING = 'pending', _('Pending')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Rejected')

    class Sex(models.TextChoices):
        FEMALE = 'female', _('Female')
        MALE = 'male', _('Male')

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='member_profile',
    )
    registration_status = models.CharField(
        _('registration status'),
        max_length=10,
        choices=RegistrationStatus.choices,
        default=RegistrationStatus.PENDING,
    )
    member_id = models.CharField(
        _('Member number'),
        max_length=10,
        unique=True,
        null=True,
        blank=True,
        validators=[
            RegexValidator(
                regex=r'^2026[0-9]{6}$',
                message=_('Enter a 10-digit member number starting with 2026.'),
            ),
        ],
    )
    national_id = models.CharField(
        _('Rwanda National ID number'),
        max_length=16,
        unique=True,
        null=True,
        blank=True,
        validators=[
            RegexValidator(
                regex=r'^[0-9]{16}$',
                message=_('Enter the 16 digits from your Rwanda National ID.'),
            ),
        ],
    )
    sex = models.CharField(
        _('sex'),
        max_length=10,
        choices=Sex.choices,
        blank=True,
        default='',
    )
    date_of_birth = models.DateField(_('date of birth'), null=True, blank=True)
    company_position = models.CharField(
        _('position in company'),
        max_length=150,
        blank=True,
    )
    phone_number = models.CharField(
        _('phone number'),
        max_length=16,
        validators=[
            RegexValidator(
                regex=r'^\+?[0-9]{8,15}$',
                message=_('Enter 8 to 15 digits, optionally prefixed with +.'),
            ),
        ],
    )
    country = models.CharField(_('country'), max_length=100, blank=True, default='')
    province = models.CharField(_('province'), max_length=100, blank=True, default='')
    district = models.CharField(_('district'), max_length=100, blank=True, default='')
    sector = models.CharField(_('sector'), max_length=100, blank=True, default='')
    cell = models.CharField(_('cell'), max_length=100, blank=True, default='')
    village = models.CharField(_('village'), max_length=150, blank=True, default='')
    photo = models.ImageField(_('photo'), upload_to='members/')
    approval_email_sent = models.BooleanField(
        _('approval email sent'),
        null=True,
        blank=True,
        default=None,
    )
    created_at = models.DateTimeField(_('registered'), auto_now_add=True)

    class Meta:
        ordering = ('user__last_name', 'user__first_name')
        verbose_name = _('registered member')
        verbose_name_plural = _('registered members')

    def __str__(self):
        return self.user.get_full_name() or self.user.email


class MemberNumberCounter(models.Model):
    last_number = models.PositiveBigIntegerField(default=2026000000)

    class Meta:
        verbose_name = _('member number counter')


class Conversation(models.Model):
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='chat_conversations',
    )
    created_at = models.DateTimeField(_('created'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated'), auto_now=True)

    class Meta:
        ordering = ('-updated_at',)


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_messages',
    )
    body = models.TextField(_('message'), blank=True)
    voice_message = models.FileField(
        _('voice message'),
        upload_to='chat/voice/',
        blank=True,
    )
    attachment = models.FileField(
        _('attachment'),
        upload_to='chat/attachments/',
        blank=True,
    )
    reply_to = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='replies',
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(_('sent'), auto_now_add=True)
    read_at = models.DateTimeField(_('read at'), null=True, blank=True)
    edited_at = models.DateTimeField(_('edited at'), null=True, blank=True)
    deleted_at = models.DateTimeField(_('deleted at'), null=True, blank=True)

    class Meta:
        ordering = ('created_at', 'id')

    def __str__(self):
        return f'{self.sender.get_full_name()}: {self.body[:40]}'


class CallSession(models.Model):
    class CallType(models.TextChoices):
        VOICE = 'voice', _('Voice call')
        VIDEO = 'video', _('Video call')

    class Status(models.TextChoices):
        RINGING = 'ringing', _('Ringing')
        ACTIVE = 'active', _('Active')
        ENDED = 'ended', _('Ended')
        DECLINED = 'declined', _('Declined')
        MISSED = 'missed', _('Missed')

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='calls',
    )
    caller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='outgoing_calls',
    )
    callee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='incoming_calls',
    )
    call_type = models.CharField(
        max_length=10,
        choices=CallType.choices,
        default=CallType.VOICE,
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.RINGING,
    )
    created_at = models.DateTimeField(_('created'), auto_now_add=True)
    answered_at = models.DateTimeField(_('answered at'), null=True, blank=True)
    ended_at = models.DateTimeField(_('ended at'), null=True, blank=True)

    class Meta:
        ordering = ('-created_at',)


class CallSignal(models.Model):
    call = models.ForeignKey(
        CallSession,
        on_delete=models.CASCADE,
        related_name='signals',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='call_signals',
    )
    kind = models.CharField(max_length=20)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('created_at', 'id')


class MessageReaction(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name='reactions',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='message_reactions',
    )
    emoji = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=('message', 'user', 'emoji'),
                name='unique_message_user_emoji_reaction',
            ),
        )


class FinancialRecord(models.Model):
    class RecordType(models.TextChoices):
        INCOME = 'income', _('Income')
        EXPENSE = 'expense', _('Expense')

    date = models.DateField(_('date'), default=timezone.localdate)
    record_type = models.CharField(
        _('record type'),
        max_length=10,
        choices=RecordType.choices,
    )
    category = models.CharField(_('category'), max_length=100)
    amount = models.DecimalField(
        _('amount (RWF)'),
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    description = models.TextField(_('description'), blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='financial_records',
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(_('created'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated'), auto_now=True)

    class Meta:
        ordering = ('-date', '-created_at')
        verbose_name = _('financial record')
        verbose_name_plural = _('financial records')

    def __str__(self):
        return f'{self.get_record_type_display()}: {self.category} ({self.date})'


class AdminProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='admin_profile',
    )
    photo = models.ImageField(
        _('profile photo'),
        upload_to='admin_profiles/',
        blank=True,
    )
    updated_at = models.DateTimeField(_('updated'), auto_now=True)

    class Meta:
        verbose_name = _('admin profile')
        verbose_name_plural = _('admin profiles')

    def __str__(self):
        return self.user.get_full_name() or self.user.get_username()


class StaffMember(models.Model):
    name = models.CharField(_('name'), max_length=150)
    position = models.CharField(_('position'), max_length=150)
    email = models.EmailField(_('email'), blank=True)
    whatsapp_number = models.CharField(
        _('WhatsApp number'),
        max_length=15,
        blank=True,
        validators=[
            RegexValidator(
                regex=r'^\d{8,15}$',
                message=_('Enter 8 to 15 digits, including the country code.'),
            ),
        ],
        help_text=_('Use digits only and include the country code.'),
    )
    photo = models.ImageField(_('photo'), upload_to='staff/', blank=True)
    sort_order = models.PositiveIntegerField(_('display order'), default=0)
    is_active = models.BooleanField(_('show on website'), default=True)

    class Meta:
        ordering = ('sort_order', 'name')
        verbose_name = _('staff member')
        verbose_name_plural = _('staff members')

    def __str__(self):
        return self.name
