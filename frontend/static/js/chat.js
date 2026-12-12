// New lines of the open chat show up without reloading the page
(function () {
    const list = document.querySelector('.chat__lines');
    const form = document.querySelector('.chat__form');
    if (!form) return;

    const toEnd = () => { list.scrollTop = list.scrollHeight; };
    toEnd();

    form.text.addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    const newsUrl = form.dataset.news;
    if (!newsUrl) return; // the first message makes the chat, with a normal form post

    let loading = Promise.resolve();
    function load() {
        // One at a time, so a line is never added twice
        loading = loading.then(() => {
            const last = [...list.querySelectorAll('[data-id]')].pop();
            return fetch(`${newsUrl}?after=${last ? last.dataset.id : 0}`)
                .then(response => response.json())
                .then(({messages}) => {
                    messages.forEach(message => {
                        const line = document.createElement('p');
                        line.className = message.mine ? 'chat__line is-mine' : 'chat__line';
                        line.dataset.id = message.id;
                        line.textContent = message.text;
                        const time = document.createElement('small');
                        time.textContent = message.time;
                        line.append(time);
                        list.append(line);
                        if (message.risky) list.append(document.getElementById('money-warning').content.cloneNode(true));
                    });
                    if (messages.length) toEnd();
                });
        }).catch(() => {});
        return loading;
    }
    document.addEventListener('news', load);

    const problem = form.querySelector('.form-message');
    form.addEventListener('submit', event => {
        event.preventDefault();
        if (!form.text.value.trim()) return;
        const button = form.querySelector('button');
        button.disabled = true;
        problem.hidden = true;
        fetch(form.action, {method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'XMLHttpRequest'}})
            .then(response => response.json())
            .then(result => {
                if (result.error) throw new Error(result.error);
                form.text.value = '';
                return load();
            })
            .catch(error => {
                problem.textContent = error instanceof TypeError || error instanceof SyntaxError ? RoomCard.tr('The message was not sent. Please try again.') : error.message;
                problem.hidden = false;
            })
            .finally(() => {
                button.disabled = false;
                form.text.focus();
            });
    });
}());
