// Photo slideshow and location map of the room and building pages
var slideIndex = 1;

function plusSlides(step) {
    showSlides(slideIndex += step);
}

function showSlides(number) {
    const slides = document.getElementsByClassName('mySlides');
    if (slides.length === 0) return;
    if (number > slides.length) slideIndex = 1;
    if (number < 1) slideIndex = slides.length;
    for (const slide of slides) slide.style.display = 'none';
    slides[slideIndex - 1].style.display = 'block';
}

showSlides(slideIndex);
setInterval(() => plusSlides(-1), 6000);

(function () {
    const holder = document.getElementById('map_building');
    if (!holder) return;

    const place = [Number(holder.dataset.lat), Number(holder.dataset.lng)];
    const map = L.map(holder, {scrollWheelZoom: false}).setView(place, 16);

    L.tileLayer('https://{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}', {
        maxZoom: 20,
        subdomains: ['mt0', 'mt1', 'mt2', 'mt3']
    }).addTo(map);

    const label = document.createElement('span');
    label.className = 'price-pin';
    label.textContent = holder.dataset.name;
    L.marker(place, {icon: L.divIcon({className: '', html: label, iconSize: [0, 0]}), keyboard: false}).addTo(map);
}());
