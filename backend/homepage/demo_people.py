"""Demo logins for agents, owners and developers, with tours, bookings, chats and an agent who was hired.

Made once, by seed_demo. The records are written directly, so no emails or text messages go out.
Every login uses DEMO_USER_PASSWORD.
"""
import datetime

from django.contrib.gis.geos import Point
from django.utils import timezone

from account.forms import TERMS_VERSION
from account.models import Agent, User
from bookings.models import AgentHire, Conversation, Message, Notification, Reservation
from homepage.models import BookTour, Listing, Room
from payment.models import RoomPayment

# name, phone, email, role, company, approved, photo, place, about
PROFILES = [
    ('Zawadi Njeri', '0700000005', 'zawadi.njeri@example.com', User.DEVELOPER, 'Zawadi Homes Ltd', True, 'demo/pic-2.png',
     (-1.1490, 36.9560), 'We build small gated estates along Thika Road and sell them off plan and finished.'),
    ('Samuel Kiptoo', '0700000006', 'samuel.kiptoo@example.com', User.OWNER, '', True, 'demo/pic-3.png',
     (-1.2921, 36.7856), 'I own an office in Kilimani and a plot in Rongai.'),
    ('Grace Achieng', '0700000007', 'grace.achieng@example.com', User.AGENT, 'Lakeside Realtors', False, 'demo/pic-4.png',
     (-0.0917, 34.7680), 'Homes and land in Kisumu and the lake region.'),
]
COMPANIES = {
    'brian.otieno@example.com': ('Otieno & Partners', 'Rentals and sales in Kilimani and Ruaka since 2014.'),
    'faith.wanjiru@example.com': ('Wanjiru Realty', 'Family homes in Westlands, Lavington and Nakuru.'),
    'kevin.mutua@example.com': ('Mutua Properties', 'Student rooms, starter homes and plots along Thika Road.'),
    'amina.hassan@example.com': ('Coast & Karen Homes', 'Cottages in Karen and holiday flats in Mombasa.'),
}
SECOND_CUSTOMER = ('Mercy Atieno', '0700000010', 'mercy.atieno@example.com')


def create_profiles():
    """Made even without a demo password, because some demo listings belong to them."""
    for number, (name, phone, email, _, company, approved, photo, (lat, lng), about) in enumerate(PROFILES, 5):
        if not Agent.objects.filter(email=email).exists():
            Agent.objects.create(
                agent_name=name, mobile_number=phone, email=email, company=company, approved=approved,
                agent_profile_picture=photo, address=Point(lng, lat, srid=4326), about=about, account_number=f'DEMO-AGENT-{number}')


def create_people(customer, password):
    """The logins and what they have going on. Does nothing the second time."""
    if User.objects.filter(email=PROFILES[0][2]).exists():
        return False

    def login(name, phone, email, role):
        user = User.objects.filter(email=email).first()
        if user is None:
            user = User(email=email)
            user.set_password(password)
        user.name, user.phone, user.role, user.country = name, phone, role, 'KE'
        user.terms_accepted_at = user.email_confirmed_at = timezone.now()
        user.terms_version = TERMS_VERSION
        user.save()
        return user

    for email, (company, about) in COMPANIES.items():
        agent = Agent.objects.get(email=email)
        agent.user = login(agent.agent_name, agent.mobile_number, email, User.AGENT)
        agent.company, agent.about = agent.company or company, agent.about or about
        agent.save()
    for name, phone, email, role, *_ in PROFILES:
        Agent.objects.filter(email=email).update(user=login(name, phone, email, role))
    mercy = login(*SECOND_CUSTOMER, User.CUSTOMER)
    if not customer.name:
        customer.name, customer.phone, customer.country = 'Demo Customer', '0700000000', 'KE'
        customer.save()

    create_rules()
    create_hires()
    create_tours(customer, mercy)
    create_bookings(customer, mercy)
    create_chats(customer, mercy)
    return True


def room(name, building):
    return Room.objects.filter(room_name=name, building__building_name=building).first()


def listing(number):
    return Listing.objects.filter(reference=f'DEMO-{number}').first()


def target(item):
    return {'room': item} if isinstance(item, Room) else {'listing': item}


def create_rules():
    """What some of the agents and owners ask for. The others take bookings without a deposit and visits for free."""
    pay = 'Demo listing: do not send money. A real listing shows a paybill and account number here.'
    rules = [
        (room('A4', 'Kilimani Heights'), None, 'Meet at the main gate on Argwings Kodhek Road. Bring your ID for the guards.', 75000,
         'One month of rent is paid as the booking deposit and counts towards your first rent.\nMove in within 30 days.\nThe deposit is returned in full if we decline your request.'),
        (room('B9', 'Kilimani Heights'), 500, 'The visit fee covers the guards and the lift card. Bring your ID.', 60000,
         'Half a month of rent holds the house for 14 days.\nIf you change your mind after that, the deposit is kept.'),
        (room('C7', 'Ruaka Skyline Apartments'), None, 'Parking for visitors is in the basement.', None,
         'No deposit to book. Bring your ID, your last three payslips and one month of rent when you sign.\nNo pets.'),
        (listing('LAND-01'), 1000, 'The fee covers transport from our Juja office to the plot. Wear closed shoes.', 50000,
         'The booking deposit is part of the price.\nPay the balance within 90 days, after your own search at the lands office.'),
        (listing('SALE-31'), None, 'See the show house first. The site is closed on Sundays.', 200000,
         '20% within 30 days, then eight equal instalments until the keys are ready.\nThe booking deposit is part of the price.'),
        (listing('SPACE-31'), None, 'Call me when you are at the reception.', None,
         'Two year lease. Three months of rent as deposit when you sign. No subletting.'),
    ]
    for item, fee, advice, deposit, terms in rules:
        if item:
            type(item).objects.filter(id=item.id).update(
                tour_fee=fee, tour_advice=advice, booking_deposit=deposit, booking_terms=terms,
                deposit_instructions=pay if deposit else '')


def create_hires():
    """The developer has handed one home to an agent. The owner is waiting for an answer about a plot."""
    agent = lambda email: Agent.objects.get(email=email)
    home, plot = listing('SALE-32'), listing('LAND-31')
    if home:
        AgentHire.objects.create(
            owner=agent('zawadi.njeri@example.com'), agent=agent('faith.wanjiru@example.com'), listing=home,
            status=AgentHire.ACCEPTED, commission='3% of the sale price',
            message='Please sell this last finished house in our Kitengela estate.', reply='Happy to. I will plan viewings from Monday.')
    if plot:
        AgentHire.objects.create(
            owner=agent('samuel.kiptoo@example.com'), agent=agent('brian.otieno@example.com'), listing=plot,
            commission='5% of the sale price', message='I live abroad and cannot show the plot myself. Can you sell it for me?')


def at(days, hour):
    return (timezone.localtime() + datetime.timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)


def create_tours(customer, mercy):
    tours = [
        (customer, room('A4', 'Kilimani Heights'), 2, 10, BookTour.CONFIRMED, 'Ask for Brian at the main gate. Please bring your ID.'),
        (customer, listing('LAND-01'), 4, 11, BookTour.SUGGESTED, 'I am in Nakuru that morning. Does this time suit you?'),
        (customer, listing('SALE-31'), 6, 14, BookTour.PENDING, ''),
        (customer, room('C7', 'Ruaka Skyline Apartments'), -6, 15, BookTour.CONFIRMED, 'See you at the basement parking.'),
        (customer, room('W12', 'Westlands Court'), -12, 10, BookTour.DECLINED, 'The tenant is still moving out. Please try again next week.'),
        (mercy, room('B9', 'Kilimani Heights'), 3, 12, BookTour.PENDING, ''),
        (mercy, listing('SPACE-31'), 3, 15, BookTour.PENDING, ''),
        (mercy, listing('SALE-32'), 5, 10, BookTour.PENDING, ''),
    ]
    for user, item, days, hour, status, reply in tours:
        if item is None:
            continue
        tour = BookTour(
            user=user, phone=user.phone or '0700000000', email=user.email, starts_at=at(days, hour), status=status,
            reply=reply, fee=item.tour_fee, **target(item))
        tour.plan_reminder()
        tour.save()


def create_bookings(customer, mercy):
    def book(user, item, status, deposit=None, message='', reply=''):
        if item is None:
            return
        payment = deposit and RoomPayment.objects.create(
            user=user, kind='booking', amount=deposit, method='mpesa', receipt=f'DEMO-BOOK-{user.id}{item.id}',
            status=RoomPayment.PENDING, **target(item))
        Reservation.objects.create(
            user=user, phone=user.phone or '0700000000', status=status, message=message, reply=reply, terms=item.booking_terms,
            deposit=deposit, payment=payment or None,
            answered_at=None if status == Reservation.REQUESTED else timezone.now(), **target(item))

    book(customer, room('A4', 'Kilimani Heights'), Reservation.REQUESTED, 75000, 'I want to move in on the first of next month.')
    book(customer, room('Penthouse', 'Westlands Court'), Reservation.ACCEPTED, None, '', 'Welcome! Collect the keys at the reception.')
    book(customer, room('G15', 'South B Gardens'), Reservation.DECLINED, None, 'Is a dog allowed?', 'Sorry, the owner does not allow pets.')
    book(mercy, listing('SPACE-31'), Reservation.REQUESTED, None, 'I need it for a small accounting firm, from next month.')
    book(mercy, room('C7', 'Ruaka Skyline Apartments'), Reservation.REQUESTED, None, 'I can bring my payslips tomorrow.')


def create_chats(customer, mercy):
    def chat(user, item, lines):
        """lines are (from the customer, text). The last line is new for the other side."""
        if item is None:
            return
        conversation = Conversation.objects.create(customer=user, agent=item.manager, **target(item))
        for number, (from_customer, text) in enumerate(lines, 1):
            Message.objects.create(
                conversation=conversation, sender=user if from_customer else item.manager.user, text=text,
                read_at=None if number == len(lines) else timezone.now())

    flat, plot, home = room('A4', 'Kilimani Heights'), listing('LAND-01'), listing('SALE-31')
    chat(customer, flat, [
        (True, 'Hello, is water included in the rent?'),
        (False, 'Hi! Yes, water and garbage collection are included. Electricity is prepaid.'),
        (True, 'Great. I have booked a tour, and I also sent the booking deposit.'),
        (False, 'I see both. I will check the deposit and confirm today.'),
    ])
    chat(customer, plot, [
        (True, 'Can I come with my own surveyor?'),
        (False, 'Of course. I suggested a new time, because the morning does not work for me.'),
    ])
    chat(mercy, home, [(True, 'Do you have a floor plan for this one?')])

    for user, icon, text, url in [
        (customer, 'fa-calendar-check', f'Your tour of Kilimani Heights A4 is confirmed for {tour_time(customer, flat)}.', '/tours/'),
        (customer, 'fa-calendar-check', f'New time suggested for {plot}: {tour_time(customer, plot)}.', '/tours/'),
        (flat and flat.manager.user, 'fa-handshake', 'Demo Customer wants to book Kilimani Heights A4. Check the deposit of KSh 75,000.', '/workspace/bookings/'),
        (flat and flat.manager.user, 'fa-user-tie', f'Samuel Kiptoo asks you to manage {listing("LAND-31")}.', '/workspace/hires/'),
        (home and home.manager.user, 'fa-calendar-plus', f'New tour request for {home} on {tour_time(customer, home)}.', '/workspace/tours/'),
    ]:
        if user:
            Notification.objects.create(user=user, icon=icon, text=text, url=url)


def tour_time(user, item):
    tour = item and BookTour.objects.filter(user=user, **target(item)).first()
    return tour.when if tour else 'soon'
