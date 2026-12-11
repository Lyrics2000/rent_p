// The filter panel on the list pages and the saved page
(function () {
    const form = document.getElementById('filter-form');
    const list = document.getElementById('room-list');
    const count = document.getElementById('room-count');
    const fields = [document.getElementById('min-price'), document.getElementById('max-price')];
    const sliders = [document.getElementById('min-range'), document.getElementById('max-range')];
    const range = form.querySelector('.price-slider__range');
    const limits = JSON.parse(form.dataset.limits);
    let lowest = Number(sliders[0].min);
    let highest = Number(sliders[0].max);
    let timer = null;
    let latest = 0;

    const clamp = value => Math.min(highest, Math.max(lowest, value));

    function paint() {
        const percent = value => (value - lowest) / ((highest - lowest) || 1) * 100;
        range.style.left = `${percent(sliders[0].value)}%`;
        range.style.right = `${100 - percent(sliders[1].value)}%`;
        // When both thumbs sit at the top end, keep the lower one on top so it can be dragged back
        sliders[0].style.zIndex = percent(sliders[0].value) > 90 ? 3 : 1;
    }

    // Moves the slider to the prices of the chosen offer, and back to its full width
    function resetPrices() {
        if (form.offer) [lowest, highest] = limits[form.offer.value];
        [...sliders, ...fields].forEach(input => { input.min = lowest; input.max = highest; });
        [sliders[0], fields[0]].forEach(input => { input.value = lowest; });
        [sliders[1], fields[1]].forEach(input => { input.value = highest; });
        paint();
    }

    // The prices only count once they are moved away from the ends
    const picked = () => ({
        ...Object.fromEntries(new FormData(form)),
        min: Number(sliders[0].value) > lowest ? sliders[0].value : '',
        max: Number(sliders[1].value) < highest ? sliders[1].value : ''
    });

    // Keeps the filters in the address, so the page can be shared and opened again
    function remember() {
        if (form.saved) return;
        const {csrfmiddlewaretoken, category, ...filters} = picked();
        const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value)).toString();
        history.replaceState(null, '', query ? `?${query}` : location.pathname);
    }

    function load() {
        clearTimeout(timer);
        const request = latest += 1;
        list.innerHTML = RoomCard.skeletons(4);
        remember();
        $.ajax({
            type: 'POST',
            url: form.dataset.url,
            data: {...Object.fromEntries(new FormData(form)), min: sliders[0].value, max: sliders[1].value},
            success: function (response) {
                if (request !== latest) return;
                count.textContent = RoomCard.tr(`${response.length} found`);
                list.innerHTML = response.map(RoomCard.card).join('') || `<p class="empty_message">${RoomCard.tr('Nothing matches. Try a wider price range or fewer filters.')}</p>`;
            },
            error: function () {
                if (request !== latest) return;
                list.innerHTML = `<p class="empty_message">${RoomCard.tr('The list could not be loaded. Please try again.')}</p>`;
            }
        });
    }

    function loadSoon() {
        clearTimeout(timer);
        timer = setTimeout(load, 300);
    }

    sliders.forEach((slider, index) => slider.addEventListener('input', () => {
        // The two thumbs may meet but not cross
        if (Number(sliders[0].value) > Number(sliders[1].value)) slider.value = sliders[1 - index].value;
        fields[index].value = slider.value;
        paint();
        loadSoon();
    }));

    fields.forEach((field, index) => field.addEventListener('change', () => {
        let value = clamp(Number(field.value) || (index === 0 ? lowest : highest));
        value = index === 0 ? Math.min(value, Number(sliders[1].value)) : Math.max(value, Number(sliders[0].value));
        field.value = sliders[index].value = value;
        paint();
        load();
    }));

    form.querySelectorAll('select').forEach(select => select.addEventListener('change', () => {
        if (select.name === 'offer') resetPrices();
        load();
    }));
    form.querySelectorAll('input[type=checkbox]').forEach(toggle => toggle.addEventListener('change', load));
    form.addEventListener('submit', event => {
        if (event.submitter && event.submitter.name === 'alert') {
            const {min, max} = picked();
            Object.entries({min, max}).forEach(([name, value]) => {
                const input = form.querySelector(`input[type=hidden][name=${name}]`) || form.appendChild(Object.assign(document.createElement('input'), {type: 'hidden', name}));
                input.value = value;
            });
            return;
        }
        event.preventDefault();
        load();
    });
    form.addEventListener('reset', () => setTimeout(() => {
        // The fields may start on a picked filter, so a reset has to empty them
        form.querySelectorAll('select').forEach(select => { select.selectedIndex = 0; });
        form.querySelectorAll('input[type=checkbox]').forEach(toggle => { toggle.checked = false; });
        if (form.tenure) form.tenure.dispatchEvent(new Event('change'));
        resetPrices();
        load();
    }));
    paint();

    // On small screens the filters stay folded, so the list is in sight
    const toggle = document.querySelector('.filter-panel__toggle');
    toggle.addEventListener('click', () => toggle.setAttribute('aria-expanded', form.classList.toggle('is-open')));
}());
