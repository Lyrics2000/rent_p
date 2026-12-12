// Place suggestions under every search box
(function () {
    const PAUSE = 350; // wait for the person to stop typing before asking

    function attach(form) {
        const input = form.querySelector('.place-search__input');
        const panel = form.querySelector('.place-search__suggestions');
        let timer = null;
        let latest = 0;

        function close() {
            latest += 1;
            panel.hidden = true;
            panel.replaceChildren();
        }

        function show(places) {
            panel.replaceChildren(...places.map(place => {
                const [title, ...rest] = place.display_name.split(', ');
                const option = document.createElement('button');
                option.type = 'button';
                option.className = 'place-search__option';
                option.innerHTML = '<i class="fas fa-map-marker-alt"></i><span><strong></strong><small></small></span>';
                option.querySelector('strong').textContent = title;
                option.querySelector('small').textContent = rest.join(', ');
                option.addEventListener('click', () => {
                    input.value = place.display_name;
                    close();
                    input.focus();
                });
                return option;
            }));
            panel.hidden = places.length === 0;
        }

        function suggest() {
            const request = latest += 1;
            const query = new URLSearchParams({ q: input.value.trim(), format: 'json', countrycodes: 'ke', limit: 6 });
            fetch(`https://nominatim.openstreetmap.org/search?${query}`)
                .then(response => response.json())
                .then(places => { if (request === latest) show(places); })
                .catch(() => close());
        }

        input.addEventListener('input', () => {
            clearTimeout(timer);
            const text = input.value.trim();
            // A sentence such as "2 bedroom near Westlands" is not the name of a place
            if (text.length < 3 || /\d/.test(text) || text.split(/\s+/).length > 4) return close();
            timer = setTimeout(suggest, PAUSE);
        });
        form.addEventListener('submit', () => clearTimeout(timer));
        form.addEventListener('keydown', event => { if (event.key === 'Escape') close(); });
        document.addEventListener('click', event => { if (!form.contains(event.target)) close(); });
    }

    document.querySelectorAll('.place-search').forEach(attach);
}());
