from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import country_calling_code_choices
from .models import (
    AdminProfile,
    Announcement,
    CallSession,
    Conversation,
    FinancialRecord,
    MemberProfile,
    Message,
    StaffMember,
)


class PageNavigationTests(TestCase):
    def registration_payload(self, **overrides):
        payload = {
            'first_name': 'Aline',
            'last_name': 'Uwase',
            'email': 'aline.uwase@example.com',
            'sex': 'female',
            'date_of_birth': '1998-05-04',
            'company_position': 'Field Coordinator',
            'country': 'Rwanda',
            'province': 'East',
            'district': 'Kirehe',
            'sector': 'Gatore',
            'cell': 'Rwantonde',
            'village': 'Cyiha',
            'phone_country_code': 'RW',
            'phone_number': '0788 123 456',
            'password1': 'Safe-Registration-Password-9482!',
            'password2': 'Safe-Registration-Password-9482!',
        }
        payload.update(overrides)
        return payload

    def member_photo_upload(self, name='member-photo.jpg'):
        image_data = BytesIO()
        Image.new('RGB', (2, 2), color='blue').save(image_data, format='JPEG')
        return SimpleUploadedFile(
            name,
            image_data.getvalue(),
            content_type='image/jpeg',
        )

    def test_homepage_opens_at_root_and_links_to_separate_pages(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="home-video"')
        self.assertContains(response, 'website/images/agriculture-tech-animation.svg')
        self.assertNotContains(response, 'Growing Agriculture.')
        self.assertNotContains(response, 'Youth Members')
        self.assertContains(response, 'KIREHE AGRI VALUE YOUTH NETWORK Ltd')
        self.assertContains(response, 'href="/about/"')
        self.assertContains(response, 'href="/staff/login/"')
        self.assertContains(response, 'href="/login/"')
        self.assertContains(response, 'href="/register/"')
        self.assertNotContains(response, 'class="contact-btn"')
        for page in ('activities', 'technology', 'impact', 'announcements', 'staff', 'contact'):
            with self.subTest(page=page):
                self.assertContains(response, f'href="/{page}/"')

    def test_account_menu_updates_after_login_and_logout(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, 'href="/login/"')
        self.assertContains(response, 'href="/register/"')
        self.assertContains(response, 'href="/staff/login/"')

        User = get_user_model()
        member = User.objects.create_user(
            username='menumember',
            email='menumember@example.com',
            password='test-password',
        )
        self.client.force_login(member)
        logged_in_response = self.client.get(reverse('home'))
        self.assertContains(logged_in_response, 'My Member Card')
        self.assertContains(logged_in_response, 'Log out')
        self.assertNotContains(logged_in_response, 'User Login')
        self.assertNotContains(logged_in_response, '>Register</a>')
        self.assertNotContains(logged_in_response, 'Admin Login')

        logout_response = self.client.post(reverse('logout'))
        self.assertRedirects(logout_response, reverse('home'))
        logged_out_response = self.client.get(reverse('home'))
        self.assertContains(logged_out_response, 'href="/login/"')
        self.assertContains(logged_out_response, 'href="/register/"')

    def test_navigation_pages_render_their_own_content(self):
        pages = {
            '/about/': 'COMPANY OVERVIEW',
            '/activities/': 'Our Main Activities',
            '/technology/': 'Innovating Agriculture Through Technology',
            '/impact/': 'Creating Opportunities for the Community',
            '/announcements/': 'Announcements',
            '/staff/': 'Meet Our Staff',
            '/contact/': "Let's Grow Together",
        }

        for url, content in pages.items():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, content)

    def test_registration_is_pending_until_an_admin_approves_it(self):
        payload = self.registration_payload()
        payload['photo'] = self.member_photo_upload()

        with TemporaryDirectory() as media_root:
            with self.settings(
                MEDIA_ROOT=media_root,
                EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
            ):
                registration_response = self.client.post(reverse('register'), payload)

                self.assertRedirects(registration_response, reverse('register'))
                User = get_user_model()
                registrant = User.objects.get(username='aline.uwase@example.com')
                self.assertFalse(registrant.is_active)
                self.assertEqual(registrant.first_name, 'Aline')
                self.assertEqual(registrant.last_name, 'Uwase')
                profile = MemberProfile.objects.get(user=registrant)
                self.assertIsNone(profile.member_id)
                self.assertEqual(profile.phone_number, '+250788123456')
                self.assertEqual(profile.sex, MemberProfile.Sex.FEMALE)
                self.assertEqual(profile.date_of_birth.isoformat(), '1998-05-04')
                self.assertEqual(profile.company_position, 'Field Coordinator')
                self.assertFalse(registrant.is_staff)
                self.assertFalse(registrant.groups.exists())
                self.assertEqual(profile.country, 'Rwanda')
                self.assertEqual(profile.province, 'East')
                self.assertEqual(profile.district, 'Kirehe')
                self.assertEqual(profile.sector, 'Gatore')
                self.assertEqual(profile.cell, 'Rwantonde')
                self.assertEqual(profile.village, 'Cyiha')
                self.assertTrue(Path(profile.photo.path).is_file())

                pending_page = self.client.get(reverse('register'))
                self.assertContains(pending_page, 'Pending')
                self.assertContains(pending_page, 'Aline Uwase')
                self.assertContains(pending_page, 'Names / Amazina')
                self.assertContains(pending_page, 'Position')
                self.assertContains(pending_page, 'Field Coordinator')
                self.assertContains(pending_page, 'Sex / Igitsina')
                self.assertContains(pending_page, '04/05/1998')
                self.assertContains(pending_page, 'Member No.')
                self.assertNotContains(pending_page, 'National ID')
                self.assertContains(pending_page, 'Kirehe')
                self.assertContains(pending_page, 'Gatore')
                self.assertContains(pending_page, 'Rwantonde')
                self.assertContains(pending_page, 'Cyiha')
                self.assertContains(pending_page, 'src="/media/members/member-photo.jpg"')
                self.assertNotContains(pending_page, 'Download card image')
                self.assertEqual(
                    self.client.get(reverse('registration_status')).json(),
                    {'status': 'pending'},
                )
                self.assertIsNone(authenticate(
                    username=registrant.email,
                    password='Safe-Registration-Password-9482!',
                ))
                self.assertEqual(self.client.get(reverse('login')).status_code, 200)
                self.assertEqual(self.client.get(reverse('member_card_image')).status_code, 404)

                admin_user = User.objects.create_superuser(
                    username='registrationadmin',
                    email='registrationadmin@example.com',
                    password='test-password',
                )
                admin_client = Client()
                admin_client.force_login(admin_user)
                admin_members_page = admin_client.get(reverse('admin:auth_user_changelist'))
                self.assertContains(admin_members_page, 'Aline Uwase')
                self.assertContains(admin_members_page, '+250788123456')
                self.assertContains(admin_members_page, 'src="/media/members/member-photo.jpg"')
                admin_member_detail = admin_client.get(
                    reverse('admin:auth_user_change', args=[registrant.pk])
                )
                self.assertContains(admin_member_detail, 'Rwanda')
                self.assertContains(admin_member_detail, 'Kirehe')
                self.assertContains(admin_member_detail, 'Rwantonde')
                self.assertContains(admin_member_detail, 'Cyiha')
                approval_response = admin_client.post(
                    reverse('admin:auth_user_changelist'),
                    {
                        'action': 'approve_registrations',
                        '_selected_action': [str(registrant.pk)],
                    },
                )

                self.assertEqual(approval_response.status_code, 302)
                registrant.refresh_from_db()
                self.assertTrue(registrant.is_active)
                self.assertEqual(
                    self.client.get(reverse('registration_status')).json(),
                    {'status': 'approved'},
                )
                self.assertEqual(
                    registrant.member_profile.registration_status,
                    MemberProfile.RegistrationStatus.APPROVED,
                )
                self.assertEqual(registrant.member_profile.member_id, '2026000001')
                self.assertTrue(registrant.member_profile.approval_email_sent)
                self.assertEqual(len(mail.outbox), 1)
                self.assertEqual(mail.outbox[0].to, [registrant.email])
                self.assertIn('2026000001', mail.outbox[0].body)
                approved_page = self.client.get(reverse('register'))
                self.assertContains(approved_page, 'Your membership is approved.')
                self.assertContains(approved_page, '2026000001')
                self.assertContains(approved_page, 'Field Coordinator')
                self.assertContains(approved_page, 'An approval notification was sent to')
                self.assertContains(approved_page, 'action="/member-card/download/"')
                self.assertContains(approved_page, 'name="language"')
                for language in ('en', 'rw', 'fr', 'sw'):
                    self.assertContains(approved_page, f'value="{language}"')
                image_response = self.client.get(reverse('member_card_image'))
                self.assertEqual(image_response['Content-Type'], 'image/png')
                self.assertTrue(image_response.content.startswith(b'\x89PNG\r\n\x1a\n'))
                with Image.open(BytesIO(image_response.content)) as card_image:
                    self.assertEqual(card_image.format, 'PNG')
                    self.assertEqual(card_image.size, (2022, 1275))
                    self.assertAlmostEqual(card_image.info['dpi'][0], 600, delta=1)
                    header_sample = card_image.getpixel(
                        (card_image.width // 2, round(5 * 2022 / 85.6))
                    )
                    self.assertEqual(header_sample, (30, 58, 138))
                    position_crop = card_image.crop((
                        round(26 * 2022 / 85.6),
                        round(card_image.height - 8 * 2022 / 85.6),
                        round(81 * 2022 / 85.6),
                        round(card_image.height - 2 * 2022 / 85.6),
                    ))
                    position_ink_pixels = sum(
                        1
                        for red, green, blue in position_crop.getdata()
                        if red < 100 and green < 100 and blue < 100
                    )
                    self.assertGreater(position_ink_pixels, 0)
                    photo_center = (
                        round(13 * 2022 / 85.6),
                        round(1275 - 21.5 * 2022 / 85.6),
                    )
                    photo_pixel = card_image.getpixel(photo_center)
                    self.assertGreater(photo_pixel[2], photo_pixel[0] + 100)
                for language in ('en', 'rw', 'fr', 'sw'):
                    language_pdf = self.client.get(
                        reverse('member_card_image'),
                        {'language': language},
                    )
                    self.assertEqual(language_pdf.status_code, 200)
                    self.assertIn(
                        f'kavy-member-card-{language}.png',
                        language_pdf['Content-Disposition'],
                    )
                unsupported_pdf = self.client.get(
                    reverse('member_card_image'),
                    {'language': 'xx'},
                )
                self.assertEqual(unsupported_pdf.status_code, 400)

                self.client.logout()
                login_response = self.client.post(
                    reverse('login'),
                    {
                        'username': registrant.email,
                        'password': 'Safe-Registration-Password-9482!',
                    },
                )
                self.assertRedirects(login_response, reverse('home'))
                self.assertContains(self.client.get(reverse('register')), 'Aline Uwase')
                self.assertEqual(self.client.get(reverse('member_card_image')).status_code, 200)

    def test_registration_status_endpoint_returns_no_account_details_without_session(self):
        response = self.client.get(reverse('registration_status'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'none'})

    def test_admin_can_reject_pending_registration_and_member_sees_rejected_status(self):
        payload = self.registration_payload()
        payload['photo'] = self.member_photo_upload()

        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                self.client.post(reverse('register'), payload)
                User = get_user_model()
                registrant = User.objects.get(username='aline.uwase@example.com')
                admin_user = User.objects.create_superuser(
                    username='rejectionadmin',
                    email='rejectionadmin@example.com',
                    password='test-password',
                )
                admin_client = Client()
                admin_client.force_login(admin_user)

                pending_list = admin_client.get(
                    reverse('admin:auth_user_changelist'),
                    {'registration_status': 'pending'},
                )
                self.assertContains(pending_list, 'Aline Uwase')
                self.assertContains(pending_list, 'Reject selected pending registrations')
                rejection_response = admin_client.post(
                    reverse('admin:auth_user_changelist'),
                    {
                        'action': 'reject_registrations',
                        '_selected_action': [str(registrant.pk)],
                    },
                )

                self.assertEqual(rejection_response.status_code, 302)
                registrant.refresh_from_db()
                self.assertFalse(registrant.is_active)
                self.assertEqual(
                    registrant.member_profile.registration_status,
                    MemberProfile.RegistrationStatus.REJECTED,
                )
                self.assertEqual(
                    self.client.get(reverse('registration_status')).json(),
                    {'status': 'rejected'},
                )
                rejected_page = self.client.get(reverse('register'))
                self.assertContains(rejected_page, 'Rejected')
                self.assertContains(rejected_page, 'Aline Uwase')
                self.assertContains(rejected_page, 'Your registration was not approved.')
                self.assertNotContains(rejected_page, 'Download card image')

    def test_registration_rejects_an_email_already_in_use(self):
        User = get_user_model()
        User.objects.create_user(
            username='existingmember',
            email='member@example.com',
            password='test-password',
        )

        payload = self.registration_payload(
            email='MEMBER@example.com',
        )
        payload['photo'] = self.member_photo_upload()
        response = self.client.post(
            reverse('register'),
            payload,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with this email already exists.')
        self.assertFalse(User.objects.filter(username='MEMBER@example.com').exists())

    def test_registration_displays_live_password_requirements_and_match_feedback(self):
        response = self.client.get(reverse('register'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.assertContains(response, 'Country calling code')
        self.assertContains(response, 'United States (+1)')
        country_choices = country_calling_code_choices()
        self.assertGreaterEqual(len(country_choices), 200)
        self.assertIn(('RW', 'Rwanda (+250)'), country_choices)
        self.assertContains(response, 'data-password-rule="similarity"')
        self.assertContains(response, 'data-password-rule="length"')
        self.assertContains(response, 'data-password-rule="common"')
        self.assertContains(response, 'data-password-rule="numeric"')
        self.assertContains(response, 'data-mismatch-text="Password doesn’t match"')
        self.assertContains(response, 'Your unique 10-digit member number will be assigned after approval.')
        for field in (
            'first_name',
            'last_name',
            'email',
            'sex',
            'date_of_birth',
            'country',
            'province',
            'district',
            'sector',
            'cell',
            'village',
            'phone_country_code',
            'phone_number',
            'photo',
        ):
            with self.subTest(field=field):
                self.assertContains(response, f'name="{field}"')
        self.assertNotContains(response, 'name="national_id"')
        self.assertNotContains(response, 'name="member_id"')
        self.assertContains(response, 'data-location-data-url="/static/website/data/rwanda-geo-data.json"')
        self.assertContains(response, 'disabled')
        self.assertContains(response, 'website/js/registration.js')

    def test_approved_members_receive_unique_sequential_numbers(self):
        with TemporaryDirectory() as media_root:
            with self.settings(
                MEDIA_ROOT=media_root,
                EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
            ):
                first_client = Client()
                first_payload = self.registration_payload()
                first_payload['photo'] = self.member_photo_upload('first.jpg')
                first_client.post(reverse('register'), first_payload)
                first = get_user_model().objects.get(email='aline.uwase@example.com')

                second_client = Client()
                second_payload = self.registration_payload(
                    email='bea@example.com',
                    first_name='Bea',
                )
                second_payload['photo'] = self.member_photo_upload('second.jpg')
                second_client.post(reverse('register'), second_payload)
                second = get_user_model().objects.get(email='bea@example.com')

                admin_user = get_user_model().objects.create_superuser(
                    username='numberingadmin',
                    email='numberingadmin@example.com',
                    password='test-password',
                )
                admin_client = Client()
                admin_client.force_login(admin_user)
                admin_client.post(
                    reverse('admin:auth_user_changelist'),
                    {
                        'action': 'approve_registrations',
                        '_selected_action': [str(first.pk), str(second.pk)],
                    },
                )

                first.member_profile.refresh_from_db()
                second.member_profile.refresh_from_db()
                self.assertEqual(first.member_profile.member_id, '2026000001')
                self.assertEqual(second.member_profile.member_id, '2026000002')
                self.assertNotEqual(first.member_profile.member_id, second.member_profile.member_id)
                self.assertEqual(len(mail.outbox), 2)

    def test_registration_does_not_require_an_id_number(self):
        payload = self.registration_payload()
        payload['photo'] = self.member_photo_upload()

        response = self.client.post(reverse('register'), payload)

        self.assertRedirects(response, reverse('register'))
        profile = MemberProfile.objects.get(user__email='aline.uwase@example.com')
        self.assertIsNone(profile.national_id)
        self.assertIsNone(profile.member_id)

    def test_approval_email_failure_is_reported_without_reverting_approval(self):
        payload = self.registration_payload()
        payload['photo'] = self.member_photo_upload()
        self.client.post(reverse('register'), payload)
        member = get_user_model().objects.get(email='aline.uwase@example.com')

        admin_user = get_user_model().objects.create_superuser(
            username='failedemailadmin',
            email='failedemailadmin@example.com',
            password='test-password',
        )
        admin_client = Client()
        admin_client.force_login(admin_user)

        with patch(
            'website.registration_services.send_mail',
            side_effect=OSError('SMTP unavailable'),
        ):
            response = admin_client.post(
                reverse('admin:auth_user_changelist'),
                {
                    'action': 'approve_registrations',
                    '_selected_action': [str(member.pk)],
                },
                follow=True,
            )

        member.refresh_from_db()
        member.member_profile.refresh_from_db()
        self.assertTrue(member.is_active)
        self.assertEqual(
            member.member_profile.registration_status,
            MemberProfile.RegistrationStatus.APPROVED,
        )
        self.assertFalse(member.member_profile.approval_email_sent)
        self.assertContains(response, 'Approval email could not be sent to:')
        self.assertContains(self.client.get(reverse('register')), 'Your approval email could not be sent.')

    def test_registration_rejects_a_district_outside_the_selected_province(self):
        payload = self.registration_payload(
            province='East',
            district='Gasabo',
        )
        payload['photo'] = self.member_photo_upload()

        response = self.client.post(reverse('register'), payload)

        self.assertEqual(response.status_code, 200)
        self.assertIn('district', response.context['form'].errors)
        self.assertFalse(
            get_user_model().objects.filter(username='aline.uwase@example.com').exists()
        )

    def test_company_overview_uses_maize_harvest_image(self):
        response = self.client.get('/about/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'photo-1551754655-cd27e38d2076')
        self.assertContains(response, 'alt="Harvested maize cobs"')

    def test_about_dropdown_links_to_separate_pages(self):
        response = self.client.get('/')

        self.assertContains(response, 'href="/about/"')
        sections = {
            'our-story': 'Building opportunity through agriculture',
            'vision-mission': 'Vision and Mission',
            'our-values': 'Our Values',
            'our-team': 'A youth-led team growing together',
            'offices': 'Our Offices and Operations',
            'policies-guidelines': 'Policies and Guidelines',
        }
        for slug, heading in sections.items():
            with self.subTest(section=slug):
                self.assertContains(response, f'href="/about/{slug}/"')
                section_response = self.client.get(f'/about/{slug}/')
                self.assertEqual(section_response.status_code, 200)
                self.assertContains(section_response, heading)

        self.assertEqual(self.client.get('/about/not-a-section/').status_code, 404)

    def test_language_selector_changes_language_across_pages(self):
        response = self.client.get('/')

        self.assertContains(response, '<option value="rw"')
        self.assertContains(response, '<option value="fr"')
        self.assertContains(response, '<option value="sw"')
        self.assertContains(response, 'class="language-form nav-language-form"')
        self.assertContains(response, 'class="language-globe"')
        self.assertContains(response, 'website/images/kavy-logo.jpg')
        self.assertContains(response, 'class="brand-logo"')
        self.assertNotContains(response, 'class="hero-logo"')
        self.assertContains(response, 'website/images/agriculture-tech-animation.svg')
        self.assertContains(response, 'Animated maize field beside a lake')

        language_labels = {
            'rw': 'Ahabanza',
            'fr': 'Accueil',
            'sw': 'Nyumbani',
        }
        for language, label in language_labels.items():
            with self.subTest(language=language):
                self.client.post('/i18n/setlang/', {'language': language, 'next': '/'})
                home_response = self.client.get('/')
                self.assertContains(home_response, f'<html lang="{language}">')
                self.assertContains(home_response, label)

        activities_response = self.client.get('/activities/')
        self.assertContains(activities_response, 'Shughuli Zetu Kuu')

    def test_language_selector_on_announcements_keeps_the_current_page(self):
        response = self.client.get('/announcements/')

        self.assertContains(response, 'class="language-form nav-language-form"')
        self.assertContains(response, 'name="next" value="/announcements/"')

        language_response = self.client.post(
            '/i18n/setlang/',
            {'language': 'fr', 'next': '/announcements/'},
        )

        self.assertEqual(language_response.status_code, 302)
        self.assertEqual(language_response['Location'], '/announcements/')
        french_response = self.client.get('/announcements/')
        self.assertContains(french_response, '<html lang="fr">')
        self.assertContains(french_response, 'Annonces')

    def test_language_control_sits_above_menu_inside_one_navbar(self):
        response = self.client.get('/')
        html = response.content

        top_row_index = html.index(b'class="navbar-top-row"')
        language_form_index = html.index(b'class="language-form nav-language-form"')
        menu_row_index = html.index(b'class="nav-links"')

        self.assertEqual(html.count(b'<header class="navbar">'), 1)
        self.assertLess(top_row_index, language_form_index)
        self.assertLess(language_form_index, menu_row_index)

    def test_language_switch_translates_every_about_page_and_other_pages(self):
        about_pages = {
            'our-story': {
                'fr': 'Créer des opportunités grâce à l’agriculture',
                'rw': 'Gutanga amahirwe binyuze mu buhinzi',
                'sw': 'Kuunda fursa kupitia kilimo',
            },
            'vision-mission': {
                'fr': 'Vision et mission',
                'rw': 'Icyerekezo n’inshingano',
                'sw': 'Maono na Dhamira',
            },
            'our-values': {
                'fr': 'Nos valeurs',
                'rw': 'Indangagaciro zacu',
                'sw': 'Maadili Yetu',
            },
            'our-team': {
                'fr': 'Une équipe de jeunes qui grandit ensemble',
                'rw': 'Itsinda ry’urubyiruko riteza imbere hamwe',
                'sw': 'Timu inayoongozwa na vijana inayokua pamoja',
            },
            'offices': {
                'fr': 'Nos bureaux et nos activités',
                'rw': 'Ibiro n’ibikorwa byacu',
                'sw': 'Ofisi na Shughuli Zetu',
            },
            'policies-guidelines': {
                'fr': 'Politiques et directives',
                'rw': 'Politiki n’amabwiriza',
                'sw': 'Sera na Miongozo',
            },
        }

        navigation_labels = {
            'fr': (
                'Présentation de l’entreprise',
                'Notre histoire',
                'Vision et mission',
                'Nos valeurs',
                'Notre équipe',
                'Nos bureaux',
                'Politiques et directives',
                'Contactez-nous',
                'Notre technologie',
                'Actualités et annonces',
                'Rencontrez notre équipe',
            ),
            'rw': (
                'Incamake y’ikigo',
                'Amateka yacu',
                'Icyerekezo n’inshingano',
                'Indangagaciro zacu',
                'Itsinda ryacu',
                'Ibiro',
                'Politiki n’amabwiriza',
                'Twandikire',
                'Ikoranabuhanga ryacu',
                'Amakuru n’amatangazo',
                'Menya abakozi bacu',
            ),
            'sw': (
                'Maelezo ya Kampuni',
                'Historia Yetu',
                'Maono na Dhamira',
                'Maadili Yetu',
                'Timu Yetu',
                'Ofisi',
                'Sera na Miongozo',
                'Wasiliana Nasi',
                'Teknolojia Yetu',
                'Habari na Matangazo',
                'Kutana na Wafanyakazi Wetu',
            ),
        }
        activities_headings = {
            'fr': 'Nos principales activités',
            'rw': "Ibikorwa byacu by'ingenzi",
            'sw': 'Shughuli Zetu Kuu',
        }
        announcements_labels = {
            'fr': 'Annonces',
            'rw': 'Amatangazo',
            'sw': 'Matangazo',
        }

        for language in ('fr', 'rw', 'sw'):
            with self.subTest(language=language):
                self.client.post('/i18n/setlang/', {'language': language, 'next': '/'})
                home_response = self.client.get('/')
                for label in navigation_labels[language]:
                    with self.subTest(menu_label=label):
                        self.assertContains(home_response, label)

                for slug, translations in about_pages.items():
                    with self.subTest(section=slug):
                        response = self.client.get(f'/about/{slug}/')
                        self.assertEqual(response.status_code, 200)
                        self.assertContains(response, translations[language])
                        self.assertContains(response, f'<html lang="{language}">')

                activities_response = self.client.get('/activities/')
                self.assertContains(activities_response, activities_headings[language])
                announcements_response = self.client.get('/announcements/')
                self.assertContains(announcements_response, announcements_labels[language])
                staff_response = self.client.get('/staff/')
                self.assertContains(staff_response, {
                    'fr': 'Rencontrez notre équipe',
                    'rw': 'Menya abakozi bacu',
                    'sw': 'Kutana na Wafanyakazi Wetu',
                }[language])

    def test_language_switch_translates_account_pages_and_country_names(self):
        expected = {
            'fr': {
                'register': 'Créer un compte',
                'login': 'Connectez-vous avec votre compte approuvé.',
                'country': 'États-Unis (+1)',
                'menu': 'S’inscrire',
            },
            'rw': {
                'register': 'Fungura konti',
                'login': 'Injira ukoresheje konti yawe yemejwe.',
                'country': 'U Rwanda (+250)',
                'menu': 'Iyandikishe',
            },
            'sw': {
                'register': 'Fungua akaunti',
                'login': 'Ingia kwa kutumia akaunti iliyoidhinishwa.',
                'country': 'Marekani (+1)',
                'menu': 'Jisajili',
            },
        }

        for language, translations in expected.items():
            with self.subTest(language=language):
                language_response = self.client.post(
                    '/i18n/setlang/',
                    {'language': language, 'next': '/register/'},
                )
                self.assertEqual(language_response.status_code, 302)
                registration_page = self.client.get('/register/')
                self.assertContains(registration_page, translations['register'])
                self.assertContains(registration_page, translations['country'])
                self.assertContains(registration_page, translations['menu'])
                login_page = self.client.get('/login/')
                self.assertContains(login_page, translations['login'])

    def test_admin_language_selector_translates_dashboard_and_returns_to_dashboard(self):
        User = get_user_model()
        board_admin = User.objects.create_superuser(
            username='languageadmin',
            email='languageadmin@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        dashboard = self.client.get(reverse('admin:index'))
        self.assertContains(dashboard, 'class="admin-language-form"')
        self.assertContains(dashboard, 'name="next" value="/admin/"')

        language_response = self.client.post(
            '/i18n/setlang/',
            {'language': 'fr', 'next': '/admin/'},
        )
        self.assertRedirects(language_response, reverse('admin:index'))
        french_dashboard = self.client.get(reverse('admin:index'))
        self.assertContains(french_dashboard, 'Nombre total de membres inscrits')
        self.assertContains(french_dashboard, 'Inscriptions en attente')
        self.assertContains(french_dashboard, 'Gérer les annonces')

    def test_announcements_page_only_shows_published_announcements(self):
        now = timezone.now()
        Announcement.objects.create(
            title='Older published notice',
            message='Published notice text',
            is_published=True,
            published_at=now - timedelta(days=2),
        )
        Announcement.objects.create(
            title='Newer published notice',
            message='Latest published notice text',
            is_published=True,
            published_at=now - timedelta(days=1),
        )
        Announcement.objects.create(
            title='Board draft',
            message='This is not public yet',
            is_published=False,
            published_at=now,
        )
        Announcement.objects.create(
            title='Future notice',
            message='This notice is scheduled',
            is_published=True,
            published_at=now + timedelta(days=1),
        )

        response = self.client.get('/announcements/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Newer published notice')
        self.assertContains(response, 'Older published notice')
        self.assertNotContains(response, 'Board draft')
        self.assertNotContains(response, 'Future notice')
        self.assertLess(
            response.content.index(b'Newer published notice'),
            response.content.index(b'Older published notice'),
        )

    def test_board_admin_can_publish_announcements(self):
        User = get_user_model()
        board_admin = User.objects.create_superuser(
            username='boardadmin',
            email='boardadmin@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        add_url = reverse('admin:website_announcement_add')
        add_page = self.client.get(add_url)
        self.assertEqual(add_page.status_code, 200)

        publish_time = timezone.localtime(timezone.now())
        response = self.client.post(add_url, {
            'title': 'Board meeting',
            'message': 'The board meeting is on Friday.',
            'published_at_0': publish_time.strftime('%Y-%m-%d'),
            'published_at_1': publish_time.strftime('%H:%M:%S'),
            'is_published': 'on',
            '_save': 'Save',
        })

        self.assertEqual(response.status_code, 302)
        announcement = Announcement.objects.get(title='Board meeting')
        self.assertTrue(announcement.is_published)
        self.client.logout()
        public_response = self.client.get('/announcements/')
        self.assertContains(public_response, 'Board meeting')
        self.assertContains(public_response, 'The board meeting is on Friday.')

    def test_staff_page_shows_active_members_in_individual_cards(self):
        StaffMember.objects.create(
            name='Aline Uwase',
            position='Program Coordinator',
            email='aline@example.com',
            whatsapp_number='250788123456',
            photo='staff/aline.jpg',
            sort_order=1,
        )
        StaffMember.objects.create(
            name='Inactive Member',
            position='Former Coordinator',
            email='former@example.com',
            whatsapp_number='250788654321',
            photo='staff/former.jpg',
            is_active=False,
            sort_order=2,
        )

        response = self.client.get('/staff/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="staff-card"', count=5)
        self.assertContains(response, 'Aline Uwase')
        self.assertContains(response, 'Program Coordinator')
        self.assertContains(response, 'mailto:aline@example.com')
        self.assertContains(response, 'https://wa.me/250788123456')
        self.assertContains(response, 'src="/media/staff/aline.jpg"')
        self.assertNotContains(response, 'Inactive Member')

    def test_managing_director_profile_shows_provided_details_and_pending_placeholders(self):
        response = self.client.get('/staff/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Nkurunziza Anastase')
        self.assertContains(response, 'Managing Director')
        self.assertContains(response, 'https://wa.me/250791259850')
        self.assertContains(response, 'Email will be added soon.')
        self.assertContains(response, 'Staff photo will be added soon.')

    def test_additional_board_staff_show_requested_titles_and_missing_whatsapp_placeholders(self):
        response = self.client.get('/staff/')

        self.assertEqual(response.status_code, 200)
        for name, position in (
            ('Gashumba Jamarie Vianey', 'Vice Chairperson (VC)'),
            ('Uwizeyamahoro Ange Liliane', 'Secretary'),
            ('Mukamariza Hoziane', 'Accountant'),
        ):
            with self.subTest(member=name):
                self.assertContains(response, name)
                self.assertContains(response, position)
        self.assertContains(response, 'WhatsApp details will be added soon.', count=3)

    def test_staff_page_has_no_edit_controls_and_admin_can_manage_staff_profiles(self):
        member = StaffMember.objects.get(name='Nkurunziza Anastase')
        edit_url = reverse('admin:website_staffmember_change', args=[member.pk])

        public_response = self.client.get('/staff/')
        self.assertNotContains(public_response, edit_url)
        self.assertNotContains(public_response, 'staff-edit-link')
        self.assertNotContains(public_response, 'Update')

        User = get_user_model()
        board_admin = User.objects.create_superuser(
            username='staffeditor',
            email='staffeditor@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        admin_response = self.client.get('/staff/')
        self.assertNotContains(admin_response, 'staff-edit-link')
        change_page = self.client.get(edit_url)
        self.assertEqual(change_page.status_code, 200)
        for field in ('name', 'position', 'email', 'whatsapp_number', 'photo', 'sort_order', 'is_active'):
            with self.subTest(field=field):
                self.assertContains(change_page, f'name="{field}"')

    def test_staff_admin_can_update_contact_details_and_photo_in_admin_panel(self):
        member = StaffMember.objects.get(name='Nkurunziza Anastase')
        User = get_user_model()
        board_admin = User.objects.create_superuser(
            username='staffupdater',
            email='staffupdater@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        image_data = BytesIO()
        Image.new('RGB', (2, 2), color='green').save(image_data, format='JPEG')
        upload = SimpleUploadedFile(
            'updated-staff-photo.jpg',
            image_data.getvalue(),
            content_type='image/jpeg',
        )

        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('admin:website_staffmember_change', args=[member.pk]),
                    {
                        'name': 'Nkurunziza Anastase Updated',
                        'position': member.position,
                        'email': 'updated@example.com',
                        'whatsapp_number': '250788123456',
                        'photo': upload,
                        'sort_order': str(member.sort_order),
                        'is_active': 'on',
                    },
                )

                self.assertEqual(response.status_code, 302)
                member.refresh_from_db()
                self.assertEqual(member.name, 'Nkurunziza Anastase Updated')
                self.assertEqual(member.email, 'updated@example.com')
                self.assertEqual(member.whatsapp_number, '250788123456')
                self.assertEqual(member.photo.name, 'staff/updated-staff-photo.jpg')
                self.assertTrue(Path(member.photo.path).is_file())

    def test_staff_update_endpoint_is_not_available_on_the_public_site(self):
        member = StaffMember.objects.get(name='Nkurunziza Anastase')
        response = self.client.post(f'/staff/{member.pk}/update/', {})
        self.assertEqual(response.status_code, 404)

    def test_admin_dashboard_has_direct_links_to_member_and_content_management(self):
        User = get_user_model()
        pending_member = User.objects.create_user(
            username='pendingdashboardmember',
            email='pendingdashboardmember@example.com',
            password='test-password',
            is_active=False,
        )
        MemberProfile.objects.create(
            user=pending_member,
            national_id='1234567890123456',
            phone_number='+250788123456',
            photo='members/pending-dashboard.jpg',
        )
        approved_member = User.objects.create_user(
            username='approveddashboardmember',
            email='approveddashboardmember@example.com',
            password='test-password',
        )
        MemberProfile.objects.create(
            user=approved_member,
            national_id='1234567890123457',
            phone_number='+250788654321',
            photo='members/approved-dashboard.jpg',
            registration_status=MemberProfile.RegistrationStatus.APPROVED,
        )
        StaffMember.objects.create(
            name='Dashboard Staff Member',
            position='Coordinator',
        )
        board_admin = User.objects.create_superuser(
            username='dashboardadmin',
            email='dashboardadmin@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        response = self.client.get(reverse('admin:index'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'View all members')
        self.assertContains(response, 'Review pending registrations')
        self.assertContains(response, 'Total registered members')
        self.assertContains(response, 'Total staff members')
        self.assertContains(response, '>2</strong>')
        self.assertContains(response, '>1</strong>')
        self.assertContains(response, f'>{StaffMember.objects.count()}</strong>')
        self.assertContains(response, 'Manage announcements')
        self.assertContains(response, 'Manage staff')
        self.assertContains(response, 'Announcements and staff')
        self.assertContains(response, 'Admin navigation')
        self.assertContains(response, 'Admin profile menu')
        self.assertContains(response, 'href="/admin/profile/">Admin profile</a>')
        self.assertContains(response, 'href="/">Back to Home</a>')
        self.assertContains(response, 'href="/messages/">Messages</a>')
        self.assertContains(response, 'href="/messages/">Open Messages</a>')
        self.assertContains(response, 'href="/admin/auth/user/">All members</a>')
        self.assertContains(
            response,
            'href="/admin/auth/user/?registration_status=pending">Pending registrations</a>',
        )
        self.assertContains(response, 'Approve selected pending registrations')
        self.assertContains(response, 'Published announcements and active staff profiles')
        self.assertContains(response, 'action="/admin/logout/"')
        self.assertNotContains(response, 'Authentication and Authorization')
        self.assertNotContains(response, '<h2>Website</h2>')

        logout_response = self.client.post(reverse('admin:logout'))
        self.assertRedirects(logout_response, reverse('home'))
        public_home = self.client.get(reverse('home'))
        self.assertContains(public_home, 'href="/login/"')
        self.assertContains(public_home, 'href="/register/"')

    def test_admin_can_upload_profile_photo_and_manage_account_from_dropdown(self):
        User = get_user_model()
        board_admin = User.objects.create_superuser(
            username='profileadmin',
            email='profileadmin@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                profile_page = self.client.get(reverse('admin_profile'))
                self.assertEqual(profile_page.status_code, 200)
                self.assertContains(profile_page, 'Upload a profile photo')
                self.assertContains(profile_page, 'enctype="multipart/form-data"')

                save_response = self.client.post(
                    reverse('admin_profile'),
                    {'photo': self.member_photo_upload('admin-photo.jpg')},
                )

                self.assertRedirects(save_response, reverse('admin_profile'))
                profile = AdminProfile.objects.get(user=board_admin)
                self.assertEqual(profile.photo.name, 'admin_profiles/admin-photo.jpg')
                self.assertTrue(Path(profile.photo.path).is_file())

                dashboard = self.client.get(reverse('admin:index'))
                self.assertContains(
                    dashboard,
                    'src="/media/admin_profiles/admin-photo.jpg"',
                )
                self.assertContains(dashboard, 'href="/admin/password_change/">Change password</a>')
                self.assertContains(dashboard, 'action="/admin/logout/"')

    def test_admin_profile_page_requires_staff_access(self):
        response = self.client.get(reverse('admin_profile'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])

    def test_board_admin_can_upload_and_manage_staff_profiles(self):
        User = get_user_model()
        board_admin = User.objects.create_superuser(
            username='staffadmin',
            email='staffadmin@example.com',
            password='test-password',
        )
        self.client.force_login(board_admin)

        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                image_data = BytesIO()
                Image.new('RGB', (2, 2), color='green').save(image_data, format='JPEG')
                upload = SimpleUploadedFile(
                    'staff-photo.jpg',
                    image_data.getvalue(),
                    content_type='image/jpeg',
                )
                response = self.client.post(
                    reverse('admin:website_staffmember_add'),
                    {
                        'name': 'Board Staff Member',
                        'position': 'Board Secretary',
                        'email': 'secretary@example.com',
                        'whatsapp_number': '250788123456',
                        'photo': upload,
                        'sort_order': '0',
                        'is_active': 'on',
                        '_save': 'Save',
                    },
                )

                self.assertEqual(response.status_code, 302)
                staff_member = StaffMember.objects.get(name='Board Staff Member')
                self.assertEqual(staff_member.photo.name, 'staff/staff-photo.jpg')
                self.assertTrue(Path(staff_member.photo.path).is_file())

    def test_activities_match_the_business_plan_and_use_no_emoji(self):
        response = self.client.get('/activities/')

        self.assertEqual(response.status_code, 200)
        for activity in ('Crop Production', 'Poultry Farming', 'Smart Irrigation', 'Agricultural Drones'):
            with self.subTest(activity=activity):
                self.assertContains(response, activity)
        self.assertContains(response, '1,000 birds')
        self.assertContains(response, '3,000')
        self.assertContains(response, 'food-processing businesses')
        self.assertNotContains(response, '🌱')
        self.assertNotContains(response, '🐔')
        self.assertNotContains(response, '💧')
        self.assertNotContains(response, '🚁')
        self.assertNotContains(response, '📦')
        self.assertNotContains(response, '🎓')


class MemberChatTests(TestCase):
    def create_member(self, username, status=MemberProfile.RegistrationStatus.APPROVED, member_id=None):
        User = get_user_model()
        member = User.objects.create_user(
            username=username,
            email=f'{username}@example.com',
            first_name=username.title(),
            last_name='Member',
            password='Member-Chat-Password-9482!',
            is_active=True,
        )
        MemberProfile.objects.create(
            user=member,
            registration_status=status,
            member_id=member_id,
            phone_number='+250788123456',
            photo='members/chat-member.jpg',
        )
        return member

    def test_approved_members_can_choose_and_message_approved_members_only(self):
        sender = self.create_member('sender', member_id='2026000001')
        recipient = self.create_member('recipient', member_id='2026000002')
        pending = self.create_member('pending', MemberProfile.RegistrationStatus.PENDING)

        self.client.force_login(sender)
        chat_page = self.client.get(reverse('member_chat'))

        self.assertEqual(chat_page.status_code, 200)
        self.assertContains(chat_page, 'Recipient Member')
        self.assertContains(chat_page, 'id="mobile-nav-toggle"')
        self.assertNotContains(chat_page, 'Pending Member')
        self.assertContains(chat_page, 'href="/messages/"')

        send_response = self.client.post(
            reverse('member_chat_thread', args=[recipient.pk]),
            {'message': 'Hello recipient'},
        )
        self.assertRedirects(send_response, reverse('member_chat_thread', args=[recipient.pk]))

        thread_response = self.client.get(reverse('member_chat_thread', args=[recipient.pk]))
        self.assertContains(thread_response, 'Hello recipient')
        self.assertContains(thread_response, 'id="member-chat-notifications"')
        self.assertContains(thread_response, 'id="member-chat-call-name"')
        self.assertContains(thread_response, 'class="member-chat-call-avatar"')

        updates_response = self.client.get(reverse('member_chat_updates', args=[recipient.pk]))
        self.assertEqual(updates_response.status_code, 200)
        self.assertEqual(updates_response.json()['messages'][0]['body'], 'Hello recipient')

        pending_response = self.client.get(reverse('member_chat_thread', args=[pending.pk]))
        self.assertEqual(pending_response.status_code, 404)

    def test_approved_member_can_chat_with_admin_and_send_voice_message(self):
        member = self.create_member('voicemember', member_id='2026000003')
        User = get_user_model()
        admin = User.objects.create_superuser(
            username='chatadmin',
            email='chatadmin@example.com',
            password='Chat-Admin-9482!',
        )

        self.client.force_login(member)
        chat_page = self.client.get(reverse('member_chat'))
        self.assertContains(chat_page, 'chatadmin@example.com')
        self.assertContains(chat_page, 'Administrator / Staff')

        voice = SimpleUploadedFile(
            'voice-message.webm',
            b'voice-data',
            content_type='audio/webm',
        )
        send_response = self.client.post(
            reverse('member_chat_thread', args=[admin.pk]),
            {'message': '', 'voice_message': voice},
        )
        self.assertRedirects(send_response, reverse('member_chat_thread', args=[admin.pk]))

        thread_response = self.client.get(reverse('member_chat_thread', args=[admin.pk]))
        self.assertContains(thread_response, 'class="member-chat-voice"')

    def test_members_can_start_answer_and_end_video_calls(self):
        caller = self.create_member('caller', member_id='2026000004')
        callee = self.create_member('callee', member_id='2026000005')

        self.client.force_login(caller)
        start_response = self.client.post(
            reverse('member_chat_call_start', args=[callee.pk]),
            {'call_type': 'video'},
        )
        self.assertEqual(start_response.status_code, 200)
        call_id = start_response.json()['call_id']
        call = CallSession.objects.get(pk=call_id)
        self.assertEqual(call.call_type, 'video')
        self.assertEqual(call.status, CallSession.Status.RINGING)

        callee_client = Client()
        callee_client.force_login(callee)
        answer_response = callee_client.post(reverse('member_chat_call_answer', args=[call_id]))
        self.assertEqual(answer_response.status_code, 200)
        call.refresh_from_db()
        self.assertEqual(call.status, CallSession.Status.ACTIVE)

        end_response = callee_client.post(reverse('member_chat_call_end', args=[call_id]))
        self.assertEqual(end_response.status_code, 200)
        call.refresh_from_db()
        self.assertEqual(call.status, CallSession.Status.ENDED)

    def test_pending_member_cannot_open_member_chat(self):
        pending = self.create_member('pendingonly', MemberProfile.RegistrationStatus.PENDING)
        self.client.force_login(pending)

        response = self.client.get(reverse('member_chat'))

        self.assertRedirects(response, reverse('register'))


class StaffRoleAccessTests(TestCase):
    def create_staff_user(self, role, username=None, email=None):
        username = username or f'{role.lower().replace(" ", "-")}@example.com'
        user = get_user_model().objects.create_user(
            username=username,
            email=email or username,
            password='Staff-Password-9482!',
            is_staff=True,
        )
        user.groups.add(Group.objects.get(name=role))
        return user

    def test_staff_login_rejects_non_staff_accounts_and_redirects_staff(self):
        login_page = self.client.get(reverse('staff_login'))
        self.assertContains(login_page, 'name="role"')
        self.assertContains(login_page, 'IT Technician')
        self.assertContains(login_page, 'Managing Director (MD)')
        self.assertContains(self.client.get(reverse('admin:login')), 'name="role"')

        User = get_user_model()
        member = User.objects.create_user(
            username='member-login@example.com',
            email='member-login@example.com',
            password='Member-Password-9482!',
        )
        response = self.client.post(
            reverse('staff_login'),
            {
                'username': member.email,
                'password': 'Member-Password-9482!',
                'role': 'Accountant',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'does not have staff login access')
        self.assertNotIn('_auth_user_id', self.client.session)

        accountant = self.create_staff_user(
            'Accountant',
            'staff-accountant',
            'staff-accountant@example.com',
        )
        staff_client = Client()
        wrong_role_response = staff_client.post(
            reverse('staff_login'),
            {
                'username': accountant.email,
                'password': 'Staff-Password-9482!',
                'role': 'MD',
            },
        )
        self.assertEqual(wrong_role_response.status_code, 200)
        self.assertContains(wrong_role_response, 'not assigned exclusively')
        self.assertNotIn('_auth_user_id', staff_client.session)

        staff_response = staff_client.post(
            reverse('staff_login'),
            {
                'username': accountant.email,
                'password': 'Staff-Password-9482!',
                'role': 'Accountant',
            },
        )
        self.assertRedirects(staff_response, reverse('staff_dashboard'))

        admin_client = Client()
        admin_response = admin_client.post(
            reverse('admin:login'),
            {
                'username': accountant.email,
                'password': 'Staff-Password-9482!',
                'role': 'Accountant',
                'next': reverse('admin:index'),
            },
        )
        self.assertRedirects(admin_response, reverse('admin:index'))

    def test_staff_routes_are_limited_to_assigned_roles(self):
        role_access = {
            'Accountant': {
                'staff_dashboard': 200,
                'staff_financial_reports': 200,
                'staff_member_directory': 403,
                'staff_pending_registrations': 403,
                'staff_system_health': 403,
            },
            'Secretary': {
                'staff_dashboard': 200,
                'staff_financial_reports': 200,
                'staff_member_directory': 200,
                'staff_pending_registrations': 403,
                'staff_system_health': 403,
            },
            'MD': {
                'staff_dashboard': 200,
                'staff_financial_reports': 200,
                'staff_member_directory': 403,
                'staff_pending_registrations': 200,
                'staff_system_health': 403,
            },
            'VC': {
                'staff_dashboard': 200,
                'staff_financial_reports': 200,
                'staff_member_directory': 403,
                'staff_pending_registrations': 200,
                'staff_system_health': 403,
            },
            'IT Technician': {
                'staff_dashboard': 200,
                'staff_financial_reports': 403,
                'staff_member_directory': 403,
                'staff_pending_registrations': 403,
                'staff_system_health': 200,
            },
        }

        for role, route_statuses in role_access.items():
            with self.subTest(role=role):
                user = self.create_staff_user(role, f'{role.lower()}@example.com')
                client = Client()
                client.force_login(user)
                for route_name, expected_status in route_statuses.items():
                    with self.subTest(route=route_name):
                        response = client.get(reverse(route_name))
                        self.assertEqual(response.status_code, expected_status)

    def test_executives_see_financial_totals_but_not_record_details(self):
        executive = self.create_staff_user('MD')
        FinancialRecord.objects.create(
            record_type=FinancialRecord.RecordType.INCOME,
            category='Membership',
            amount='12500.00',
            description='Confidential transaction note',
        )
        client = Client()
        client.force_login(executive)

        response = client.get(reverse('staff_financial_reports'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '12500')
        self.assertNotContains(response, 'Confidential transaction note')
        self.assertNotContains(response, 'Recorded by')

    def test_it_staff_can_manage_site_content_but_not_users_or_finances(self):
        technician = self.create_staff_user('IT Technician')
        client = Client()
        client.force_login(technician)

        dashboard = client.get(reverse('admin:index'))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, 'Staff Dashboard')
        self.assertNotContains(dashboard, 'Total registered members')
        self.assertNotContains(dashboard, 'All members')
        self.assertEqual(
            client.get(reverse('admin:website_announcement_changelist')).status_code,
            200,
        )
        self.assertEqual(
            client.get(reverse('admin:website_staffmember_changelist')).status_code,
            200,
        )
        self.assertEqual(
            client.get(reverse('admin:auth_user_changelist')).status_code,
            403,
        )
        self.assertEqual(
            client.get(reverse('admin:website_financialrecord_changelist')).status_code,
            403,
        )

    def test_executives_can_manage_public_staff_profiles(self):
        for role in ('MD', 'VC'):
            with self.subTest(role=role):
                client = Client()
                client.force_login(self.create_staff_user(role))
                self.assertEqual(
                    client.get(
                        reverse('admin:website_staffmember_changelist')
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.get(
                        reverse('admin:website_staffmember_add')
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.get(reverse('admin:website_announcement_changelist')).status_code,
                    200,
                )
                self.assertEqual(
                    client.get(reverse('admin:auth_user_changelist')).status_code,
                    403,
                )

    def test_executives_can_approve_or_reject_pending_registrations(self):
        User = get_user_model()
        executive = self.create_staff_user('MD')
        approvable_member = User.objects.create_user(
            username='approve-this-member@example.com',
            email='approve-this-member@example.com',
            password='Member-Password-9482!',
            is_active=False,
        )
        approvable_profile = MemberProfile.objects.create(
            user=approvable_member,
            phone_number='+250788123456',
            photo='members/approve-this-member.jpg',
        )
        rejectable_member = User.objects.create_user(
            username='reject-this-member@example.com',
            email='reject-this-member@example.com',
            password='Member-Password-9482!',
            is_active=False,
        )
        rejectable_profile = MemberProfile.objects.create(
            user=rejectable_member,
            phone_number='+250788654321',
            photo='members/reject-this-member.jpg',
        )
        client = Client()
        client.force_login(executive)

        with self.settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
            pending_page = client.get(reverse('staff_pending_registrations'))
            self.assertContains(pending_page, 'Approve')
            self.assertContains(pending_page, 'Reject')
            approve_response = client.post(
                reverse(
                    'staff_registration_decision',
                    args=(approvable_member.pk, 'approve'),
                ),
                follow=True,
            )
            self.assertEqual(approve_response.status_code, 200)
            self.assertContains(approve_response, 'Member registration approved.')

        approvable_profile.refresh_from_db()
        approvable_member.refresh_from_db()
        self.assertEqual(
            approvable_profile.registration_status,
            MemberProfile.RegistrationStatus.APPROVED,
        )
        self.assertTrue(approvable_member.is_active)
        self.assertEqual(approvable_profile.member_id, '2026000001')

        reject_response = client.post(
            reverse(
                'staff_registration_decision',
                args=(rejectable_member.pk, 'reject'),
            ),
            follow=True,
        )
        self.assertEqual(reject_response.status_code, 200)
        self.assertContains(reject_response, 'Member registration rejected.')
        rejectable_profile.refresh_from_db()
        rejectable_member.refresh_from_db()
        self.assertEqual(
            rejectable_profile.registration_status,
            MemberProfile.RegistrationStatus.REJECTED,
        )
        self.assertFalse(rejectable_member.is_active)

    def test_non_executives_cannot_change_pending_registration_status(self):
        accountant = self.create_staff_user('Accountant')
        member = get_user_model().objects.create_user(
            username='restricted-approval@example.com',
            email='restricted-approval@example.com',
            password='Member-Password-9482!',
            is_active=False,
        )
        profile = MemberProfile.objects.create(
            user=member,
            phone_number='+250788123456',
            photo='members/restricted-approval.jpg',
        )
        client = Client()
        client.force_login(accountant)

        response = client.post(
            reverse('staff_registration_decision', args=(member.pk, 'approve')),
        )

        self.assertEqual(response.status_code, 403)
        profile.refresh_from_db()
        self.assertEqual(
            profile.registration_status,
            MemberProfile.RegistrationStatus.PENDING,
        )
