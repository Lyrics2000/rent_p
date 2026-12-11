// Keeps the message and notification counts of the header up to date
(function () {
    function refresh() {
        fetch('/news/', {headers: {'X-Requested-With': 'XMLHttpRequest'}})
            .then(response => response.json())
            .then(counts => {
                document.querySelectorAll('[data-count]').forEach(badge => {
                    const count = counts[badge.dataset.count];
                    badge.textContent = count;
                    badge.hidden = !count;
                });
            })
            .catch(() => {});
    }

    function announce() {
        refresh();
        document.dispatchEvent(new Event('news'));
    }

    let wait = 2000;
    let lost = false;
    function connect() {
        const socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/news/`);
        socket.onopen = () => {
            wait = 2000;
            if (lost) announce(); // something may have come in while the connection was down
            lost = false;
        };
        socket.onmessage = announce;
        socket.onclose = () => {
            lost = true;
            setTimeout(connect, wait);
            wait = Math.min(wait * 2, 60000);
        };
    }
    connect();
}());
