ACCOUNTANT = 'Accountant'
SECRETARY = 'Secretary'
MANAGING_DIRECTOR = 'MD'
VICE_CHAIR = 'VC'
IT_TECHNICIAN = 'IT Technician'

STAFF_ROLES = (
    ACCOUNTANT,
    SECRETARY,
    MANAGING_DIRECTOR,
    VICE_CHAIR,
    IT_TECHNICIAN,
)

FINANCIAL_REPORT_ROLES = (
    ACCOUNTANT,
    SECRETARY,
    MANAGING_DIRECTOR,
    VICE_CHAIR,
)

EXECUTIVE_ROLES = (MANAGING_DIRECTOR, VICE_CHAIR)


def has_staff_role(user, *roles):
    if user.is_superuser:
        return True
    return (
        user.is_authenticated
        and user.is_staff
        and user.groups.filter(name__in=roles).exists()
    )
