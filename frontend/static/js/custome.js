




// L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
//     attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
// }).addTo(map);




// index
let menu = document.querySelector('#menu-bars');
let navbar = document.querySelector('.navbar');

menu.onclick = () =>{
    navbar.classList.toggle('active');
    menu.classList.toggle('fa-times');
}

window.onscroll = () =>{
    navbar.classList.remove('active');
    menu.classList.remove('fa-times');
}

// The account menu opens on hover with a mouse, and on click or tap everywhere
(function () {
    const account = document.querySelector('.account-menu');
    const button = account.querySelector('button');
    const open = state => {
        account.classList.toggle('is-open', state);
        button.setAttribute('aria-expanded', state);
    };
    account.addEventListener('pointerenter', event => { if (event.pointerType === 'mouse') open(true); });
    account.addEventListener('pointerleave', event => { if (event.pointerType === 'mouse') open(false); });
    button.addEventListener('click', event => {
        // A mouse has already opened it by hovering
        if (event.detail === 0 || !matchMedia('(hover: hover)').matches) open(!account.classList.contains('is-open'));
    });
    account.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            open(false);
            button.focus();
        }
    });
    document.addEventListener('click', event => { if (!account.contains(event.target)) open(false); });
    account.addEventListener('focusout', event => { if (event.relatedTarget && !account.contains(event.relatedTarget)) open(false); });
}());
