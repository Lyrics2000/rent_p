// Filters that depend on each other, in the home search, the map bar and the filter panel
(function () {
    function setUp(group) {
        const named = name => group.querySelector(`[name=${name}]`);

        // How long a lease has left only matters for leasehold land
        const tenure = named('tenure');
        const yearsLeft = named('years_left');
        function matchLease() {
            yearsLeft.disabled = tenure.value !== 'leasehold';
            if (yearsLeft.disabled) yearsLeft.value = '';
        }
        if (tenure) {
            tenure.addEventListener('change', matchLease);
            matchLease();
        }

        // Prices to buy and prices to rent are far apart, so each has its own list
        const offer = named('offer');
        if (offer && group.dataset.steps) {
            const steps = JSON.parse(group.dataset.steps);
            offer.addEventListener('change', () => ['min', 'max'].forEach(name => {
                const list = named(name);
                list.replaceChildren(list.options[0], ...steps[offer.value].map(step => new Option(RoomCard.price(step), step)));
                list.value = '';
            }));
        }
    }

    document.querySelectorAll('[data-search-filters]').forEach(setUp);

    // On the home page each kind of property shows its own filters
    const home = document.querySelector('.home-search__form');
    if (!home) return;
    function showCategory() {
        home.querySelectorAll('fieldset[data-category]').forEach(fieldset => {
            fieldset.hidden = fieldset.disabled = fieldset.dataset.category !== home.category.value;
        });
    }
    home.querySelectorAll('[name=category]').forEach(radio => radio.addEventListener('change', showCategory));
    // The browser may bring back an earlier choice
    showCategory();
    window.addEventListener('pageshow', showCategory);
}());
