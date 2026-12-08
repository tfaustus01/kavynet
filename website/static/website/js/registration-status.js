document.addEventListener('DOMContentLoaded', function () {
    const card = document.querySelector('[data-registration-status]');
    if (!card) return;

    const errorMessage = card.querySelector('[data-status-error]');
    const statusUrl = card.dataset.statusUrl;

    async function checkStatus() {
        try {
            const response = await fetch(statusUrl, {
                headers: {'X-Requested-With': 'XMLHttpRequest'},
                credentials: 'same-origin',
            });
            if (!response.ok) {
                throw new Error('Registration status request failed.');
            }

            const result = await response.json();
            if (result.status === 'approved' || result.status === 'rejected') {
                window.location.reload();
                return;
            }
            if (result.status === 'none') {
                window.location.reload();
                return;
            }
            errorMessage.hidden = true;
        } catch (error) {
            errorMessage.hidden = false;
        }
    }

    window.setInterval(checkStatus, 10000);
});
