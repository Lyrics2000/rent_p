// Loads the properties of the searched place and shows them as cards and as pins on the map
var MYLIBRARY = MYLIBRARY || (function(){
    var _args = {}; // private
    var rooms = [];
    var latest = 0;
    var timer = null;

    const container = document.getElementById('card-container');
    const count = document.getElementById('room-count');
    const filters = document.getElementById('map-filters');
    const form = document.getElementById('place-form'); // the filters belong to it too
    const selects = [...filters.querySelectorAll('select[name]')];
    const toggles = [...filters.querySelectorAll('input[type=checkbox]')];
    const tr = RoomCard.tr;

    function nothingHere() {
        const types = selects.filter(select => select.name === 'beds').flatMap(select => [...select.options].map(option => option.value).filter(Boolean));
        return `
        <div class="no-rooms">
            <span class="no-rooms__icon"><i class="fas fa-home"></i></span>
            <h2>${tr('Nothing here yet')}</h2>
            <p>${tr('Try another place, or pick a county below.')}</p>
            ${types.length === 0 ? '' : `<h3>${tr('Near me')}</h3>
            <ul class="no-rooms__types">
                ${types.map(type => `<li><button type="button" onclick="getLocation('${type}')">${tr(type)}</button></li>`).join('')}
            </ul>`}
            <h3>${tr('Browse by county')}</h3>
            <ul class="no-rooms__counties">
                ${COUNTIES.map(county => `<li><button type="button" data-county="${RoomCard.escapeHtml(county)}" onclick="searchCounty(this.dataset.county)">${RoomCard.escapeHtml(county)}</button></li>`).join('')}
            </ul>
        </div>`;
    }

    function show() {
        count.textContent = tr(`${rooms.length} found`);
        if (rooms.length > 0) {
            container.innerHTML = rooms.map(RoomCard.card).join('');
        } else if (toggles.some(toggle => toggle.checked) || selects.some(select => select.value && select.name !== 'offer')) {
            container.innerHTML = `<p class="empty_message">${tr('Nothing matches. Try a wider price range or fewer filters.')}</p>`;
        } else {
            container.innerHTML = nothingHere();
        }
        MAPINITIALIZER.showRooms(rooms);
    }

    function load() {
        const request = latest += 1;
        container.innerHTML = RoomCard.skeletons(6);
        count.textContent = 'Looking';
        $.ajax({
            type: 'POST',
            data: {..._args.data, ...Object.fromEntries(new FormData(form))},
            url: _args.url,
            success: function (response) {
                if (request !== latest) return;
                rooms = response;
                show();
            },
            error: function () {
                if (request !== latest) return;
                count.textContent = '';
                container.innerHTML = `<p class="empty_message">${tr('The list could not be loaded. Please try again.')}</p>`;
            }
        });
    }

    // Pointing at a card shows where the property is
    let hovered = null;
    container.addEventListener('mouseover', event => {
        const card = event.target.closest('.room-card[data-key]');
        if (!card || card === hovered) return;
        hovered = card;
        const room = rooms.find(room => room.card.key === card.dataset.key);
        if (room) MAPINITIALIZER.focusRoom(room);
    });
    container.addEventListener('mouseleave', () => { hovered = null; });

    // One filter can change another (see search_filters.js), so wait for all of them
    [...selects, ...toggles].forEach(field => field.addEventListener('change', () => {
        clearTimeout(timer);
        timer = setTimeout(load);
    }));
    document.getElementById('clear-filters').addEventListener('click', () => {
        toggles.forEach(toggle => { toggle.checked = false; });
        selects.forEach(select => {
            select.selectedIndex = 0;
            select.dispatchEvent(new Event('change'));
        });
    });

    return {
        init : function(Args) {
            _args = Args;
        },
        getALlCards : load
    };
}());
