// Draws properties that arrive as JSON, from the "card" of each one (Room.card and Listing.card in models.py).
// templates/homepage/room_card.html draws the same card on the server, keep the two in step.
const RoomCard = (function () {
    const savedKeys = new Set(JSON.parse(document.getElementById('saved_keys').textContent));

    // The words of the picked language. Empty in English. growth/templatetags/words.py has the same rules
    const words = JSON.parse(document.getElementById('script_words').textContent);
    const NUMBER = /\d[\d,./]*\d|\d/g;

    function tr(text) {
        if (!text || words[text]) return words[text] || text;
        const numbers = text.match(NUMBER) || [];
        const found = words[text.replace(NUMBER, '#')];
        if (found) return numbers.reduce((result, number) => result.replace('#', number), found);
        return text.includes(', ') ? text.split(', ').map(tr).join(', ') : text;
    }

    function escapeHtml(value) {
        return String(value === null || value === undefined ? '' : value)
            .replace(/[&<>"']/g, character => `&#${character.charCodeAt(0)};`);
    }

    function price(amount) {
        return `KSh ${Math.round(Number(amount)).toLocaleString('en-US')}`;
    }

    // 8500 becomes 8.5K, 1250000 becomes 1.25M
    function shortPrice(amount) {
        if (amount >= 1000000) return `${+(amount / 1000000).toFixed(amount < 10000000 ? 2 : 1)}M`;
        if (amount >= 1000) return `${+(amount / 1000).toFixed(1)}K`;
        return String(Math.round(amount));
    }

    function heart(card) {
        const saved = savedKeys.has(card.key);
        const label = tr(saved ? 'Remove from saved' : 'Save');
        return `<a class="room-card__heart ${saved ? 'is-saved' : ''}" href="${saved ? card.unsave_url : card.save_url}" aria-label="${label}" title="${label}"><i class="${saved ? 'fas' : 'far'} fa-heart"></i></a>`;
    }

    function draw(card, className, facts) {
        const name = escapeHtml(`${card.title} ${card.subtitle}`.trim());
        return `
        <article class="room-card ${className}" data-key="${card.key}">
            <div class="room-card__media">
                <a href="${card.url}" aria-label="View ${name}"><img src="${escapeHtml(card.photo)}" alt="${name}"></a>
                <span class="room-card__badge">${escapeHtml(tr(card.badge))}</span>
                ${card.verified ? '<span class="room-card__verified"><i class="fas fa-check-circle"></i> ' + tr('Verified agent') + '</span>' : ''}
                ${heart(card)}
            </div>
            <div class="room-card__body">
                <p class="room-card__price">${escapeHtml(card.price)}${card.period ? ` <small>${escapeHtml(tr(card.period))}</small>` : ''}</p>
                <h3 class="room-card__title"><a href="${card.url}">${escapeHtml(card.title)}${card.subtitle ? ` <span>${escapeHtml(card.subtitle)}</span>` : ''}</a></h3>
                ${card.location ? `<p class="room-card__location"><i class="fas fa-map-marker-alt"></i> ${escapeHtml(card.location)}</p>` : ''}
                <ul class="room-card__facts">${facts.map(fact => `<li><i class="fas ${fact.icon}"></i> ${escapeHtml(tr(fact.text))}</li>`).join('')}</ul>
                <div class="room-card__actions">
                    <a class="button button--ghost" href="${card.tour_url}">${escapeHtml(tr(card.tour_label))}</a>
                    <a class="button" href="${card.url}">${tr('View details')}</a>
                </div>
            </div>
        </article>`;
    }

    return {
        tr: tr,
        price: price,
        escapeHtml: escapeHtml,

        card: item => draw(item.card, '', item.card.facts),

        // The small card that opens over a pin on the map
        popup: item => draw(item.card, 'room-card--popup', item.card.facts.slice(0, 3)),

        // With a count, the pin stands for several properties and shows the lowest price
        pin: (amount, count) => `<span class="price-pin">${count ? `${shortPrice(amount)}+ <b>${count}</b>` : shortPrice(amount)}</span>`,

        skeletons: count => `
        <div class="room-card room-card--loading" aria-hidden="true">
            <div class="room-card__media skeleton"></div>
            <div class="room-card__body">
                <div class="skeleton" style="width:50%;height:2rem"></div>
                <div class="skeleton" style="width:80%;height:1.6rem"></div>
                <div class="skeleton" style="width:60%;height:1.4rem"></div>
                <div class="skeleton" style="width:100%;height:4rem"></div>
            </div>
        </div>`.repeat(count)
    };
}());
