document.addEventListener('DOMContentLoaded', function () {
    const form = document.querySelector('[data-registration-form]');
    if (!form) return;

    const locationFields = ['country', 'province', 'district', 'sector', 'cell', 'village']
        .map(function (level) {
            return form.querySelector('[data-location-level="' + level + '"]');
        });
    const locationError = form.querySelector('[data-location-error]');

    function setLocationOptions(select, values, selectedValue) {
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = select.dataset.placeholder;
        select.replaceChildren(placeholder);

        values.forEach(function (value) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = value;
            select.append(option);
        });

        select.value = values.includes(selectedValue) ? selectedValue : '';
        select.disabled = values.length === 0;
    }

    async function initializeLocationFields() {
        if (locationFields.some(function (field) { return !field; })) return;

        const savedValues = locationFields.map(function (field) { return field.value; });
        const [country, province, district, sector, cell, village] = locationFields;

        locationFields.forEach(function (field) {
            field.dataset.placeholder = field.options[0]?.textContent || '';
        });

        try {
            const response = await fetch(form.dataset.locationDataUrl, {
                credentials: 'same-origin',
            });
            if (!response.ok) {
                throw new Error('Rwanda location data request failed.');
            }

            const locations = await response.json();

            function updateProvince(selectedValue) {
                const provinces = country.value === 'Rwanda'
                    ? Object.keys(locations).sort()
                    : [];
                setLocationOptions(province, provinces, selectedValue);
                updateDistrict('');
            }

            function updateDistrict(selectedValue) {
                const districts = locations[province.value]
                    ? Object.keys(locations[province.value]).sort()
                    : [];
                setLocationOptions(district, districts, selectedValue);
                updateSector('');
            }

            function updateSector(selectedValue) {
                const sectors = locations[province.value]?.[district.value]
                    ? Object.keys(locations[province.value][district.value]).sort()
                    : [];
                setLocationOptions(sector, sectors, selectedValue);
                updateCell('');
            }

            function updateCell(selectedValue) {
                const cells = locations[province.value]?.[district.value]?.[sector.value] || {};
                setLocationOptions(cell, Object.keys(cells).sort(), selectedValue);
                updateVillage('');
            }

            function updateVillage(selectedValue) {
                const villages = locations[province.value]?.[district.value]?.[sector.value]?.[cell.value] || [];
                setLocationOptions(village, villages, selectedValue);
            }

            setLocationOptions(country, ['Rwanda'], savedValues[0]);
            updateProvince(savedValues[1]);
            updateDistrict(savedValues[2]);
            updateSector(savedValues[3]);
            updateCell(savedValues[4]);
            updateVillage(savedValues[5]);

            country.addEventListener('change', function () { updateProvince(''); });
            province.addEventListener('change', function () { updateDistrict(''); });
            district.addEventListener('change', function () { updateSector(''); });
            sector.addEventListener('change', function () { updateCell(''); });
            cell.addEventListener('change', function () { updateVillage(''); });
            locationError.hidden = true;
        } catch (error) {
            locationError.hidden = false;
        }
    }

    initializeLocationFields();

    const password = form.querySelector('#id_password1');
    const confirmation = form.querySelector('#id_password2');
    const firstName = form.querySelector('#id_first_name');
    const lastName = form.querySelector('#id_last_name');
    const email = form.querySelector('#id_email');
    const matchMessage = form.querySelector('[data-password-match]');
    const commonPasswords = new Set([
        '12345678', '123456789', '1234567890', 'abc123', 'admin', 'admin123',
        'iloveyou', 'letmein', 'password', 'password1', 'password123',
        'qwerty', 'qwerty123', 'welcome', 'welcome1',
    ]);

    function updateRules() {
        const value = password.value;
        const normalized = value.toLocaleLowerCase();
        const references = [firstName.value, lastName.value, email.value.split('@')[0]]
            .map(function (item) { return item.trim().toLocaleLowerCase(); })
            .filter(function (item) { return item.length >= 3; });
        const isSimilar = references.some(function (item) {
            return normalized.includes(item);
        });
        const checks = {
            similarity: value.length > 0 && !isSimilar,
            length: value.length >= 8,
            common: value.length > 0 && !commonPasswords.has(normalized),
            numeric: value.length > 0 && !/^\d+$/.test(value),
        };

        form.querySelectorAll('[data-password-rule]').forEach(function (rule) {
            rule.classList.toggle('is-met', checks[rule.dataset.passwordRule]);
        });
    }

    function updatePasswordMatch() {
        const hasInput = password.value.length > 0 || confirmation.value.length > 0;
        if (!hasInput) {
            matchMessage.hidden = true;
            matchMessage.textContent = '';
            matchMessage.removeAttribute('data-state');
            return;
        }

        const matches = password.value.length > 0 && password.value === confirmation.value;
        matchMessage.hidden = false;
        matchMessage.dataset.state = matches ? 'match' : 'mismatch';
        matchMessage.textContent = matches
            ? matchMessage.dataset.matchText
            : matchMessage.dataset.mismatchText;
    }

    [password, firstName, lastName, email].forEach(function (field) {
        field.addEventListener('input', updateRules);
    });
    [password, confirmation].forEach(function (field) {
        field.addEventListener('input', updatePasswordMatch);
    });

    updateRules();
    updatePasswordMatch();
});
