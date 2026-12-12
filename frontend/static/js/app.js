// Installing the site as an app, and the buttons that copy a link
(function () {
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});

    // Browsers that can install the site say so with this event. Others never show the button
    const install = document.getElementById('install-app');
    let question = null;
    window.addEventListener('beforeinstallprompt', event => {
        event.preventDefault();
        question = event;
        install.hidden = false;
    });
    install.addEventListener('click', () => {
        question.prompt();
        install.hidden = true;
    });
    window.addEventListener('appinstalled', () => { install.hidden = true; });

    // Tells the owner of the page how often people call or share, see insights/counting.py
    document.querySelectorAll('[data-subject]').forEach(part => part.addEventListener('click', event => {
        const link = event.target.closest('a[href^="tel:"], a[href^="https://wa.me/"], [data-share]');
        if (!link || !navigator.sendBeacon) return;
        const data = new FormData();
        data.append('subject', part.dataset.subject);
        data.append('kind', link.matches('a[href^="tel:"]') ? 'call' : 'share');
        navigator.sendBeacon('/press/', data);
    }));

    document.querySelectorAll('[data-share]').forEach(button => button.addEventListener('click', () => {
        const url = button.dataset.share;
        const copied = () => { button.textContent = RoomCard.tr('Link copied'); };
        if (navigator.clipboard) navigator.clipboard.writeText(url).then(copied, () => prompt(RoomCard.tr('Copy this link'), url));
        else prompt(RoomCard.tr('Copy this link'), url);
    }));
}());
