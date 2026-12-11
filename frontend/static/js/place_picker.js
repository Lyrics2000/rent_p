// The map of the property form: a click sets the place
(function () {
    const holder = document.getElementById('place_picker');
    if (!holder) return;
    const lat = document.getElementById('id_lat');
    const lng = document.getElementById('id_lng');
    const area = document.getElementById('id_area');
    const found = document.querySelector('.place-picker__find');

    const map = L.map(holder, {scrollWheelZoom: false}).setView([-1.2921, 36.8219], 11);
    L.tileLayer('https://{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}', {
        maxZoom: 20,
        subdomains: ['mt0', 'mt1', 'mt2', 'mt3']
    }).addTo(map);

    let marker = null;
    function place(position) {
        const icon = L.divIcon({className: '', html: '<span class="price-pin">Here</span>', iconSize: [0, 0]});
        if (marker) marker.setLatLng(position);
        else marker = L.marker(position, {icon: icon}).addTo(map);
        lat.value = position.lat.toFixed(6);
        lng.value = position.lng.toFixed(6);
    }

    if (lat.value && lng.value) {
        place(L.latLng(Number(lat.value), Number(lng.value)));
        map.setView(marker.getLatLng(), 15);
    }
    map.on('click', event => place(event.latlng));

    // Moves the map to the typed area. The person still clicks the exact spot.
    found.addEventListener('click', () => {
        if (!area.value.trim()) return area.focus();
        const query = new URLSearchParams({q: area.value.trim(), format: 'json', countrycodes: 'ke', limit: 1});
        found.disabled = true;
        fetch(`https://nominatim.openstreetmap.org/search?${query}`)
            .then(response => response.json())
            .then(places => {
                found.textContent = places.length ? 'Show on map' : 'Not found, try a bigger town';
                if (places.length) map.setView([places[0].lat, places[0].lon], 15);
            })
            .catch(() => { found.textContent = 'Not available, zoom in yourself'; })
            .finally(() => { found.disabled = false; });
    });
}());
