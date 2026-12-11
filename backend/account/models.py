from django.db import models
from django.core.validators import RegexValidator
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.gis.db import models as md
import os
import random

from .countries import COUNTRIES

# Create your models here.
validate_phone = RegexValidator(r'^\+?[0-9][0-9 ]{8,17}$',"Enter a phone number, like 0712 345 678 or +254 712 345 678.")

def get_filename_ext(filepath):
    base_name = os.path.basename(filepath)
    name,ext = os.path.splitext(base_name)
    return name, ext

def upload_image_path(instance,filename):
    new_filename = random.randint(1,999992345677653234)
    name, ext = get_filename_ext(filename)
    final_filename = '{new_filename}{ext}'.format(new_filename=new_filename,ext = ext)
    return "thumbnails/{new_filename}/{final_filename}".format(new_filename=new_filename,final_filename = final_filename )



class Agent(md.Model):
    """The public profile that properties are listed under: an agent, a property owner or a developer."""
    agent_id = models.AutoField(primary_key=True,help_text="agent primary id")
    user = models.OneToOneField('User',on_delete=models.SET_NULL,blank=True,null=True,related_name='agent_profile',help_text="The login that manages this profile. Tour requests and chats go to it")
    agent_profile_picture = models.ImageField(upload_to = upload_image_path,blank = True,null =  True,help_text="The agent picture")
    agent_name = models.CharField(max_length=100,help_text="agent name")
    company = models.CharField(max_length=150,blank=True,help_text="Agency or company, shown under the name")
    licence_number = models.CharField(max_length=60,blank=True,help_text="Estate agent licence or company registration number. Only staff see it")
    about = models.TextField(blank=True,help_text="Shown on the public profile page")
    mobile_number = models.CharField(max_length=20,help_text="agent phone number")
    email = models.EmailField(max_length=255,help_text="agent email")
    approved = models.BooleanField(default=False,help_text="if true the profile shows on the site")
    verified_at = models.DateTimeField(blank=True,null=True,editable=False,help_text="When staff had approved all documents. Gives the verified badge")
    address = md.PointField(srid=4326,help_text="agent address",blank=True,null=True)

    account_number = models.CharField(max_length=30, help_text="bank account",blank=True)

    def __str__(self):
        return self.agent_name

    @property
    def kind(self):
        """Agent, Property owner or Developer. Profiles without a login are agents."""
        if self.user and self.user.role != User.CUSTOMER:
            return self.user.get_role_display()
        return 'Agent'

    class Meta:
        verbose_name_plural = 'Agents'


class UserManager(BaseUserManager):

    def create_user(self, email, password=None):

        if email is None:
            raise TypeError('Users must have an email address.')

        user = self.model(email=self.normalize_email(email))
        user.set_password(password)
        user.save()

        return user

    def create_superuser(self, email, password):

        if password is None:
            raise TypeError('Superusers must have a password.')

        user = self.create_user(email, password)
        user.is_superuser = True
        user.is_staff = True
        user.save()

        return user

class User(AbstractUser):

    first_name =  None
    last_name = None
    username = None
    email = models.EmailField(verbose_name='email',max_length=255,unique=True)
    CUSTOMER, AGENT, OWNER, DEVELOPER = 'customer', 'agent', 'owner', 'developer'
    ROLES = ((CUSTOMER,'Customer'),(AGENT,'Agent'),(OWNER,'Property owner'),(DEVELOPER,'Developer'))

    name = models.CharField(max_length=100,blank=True)
    phone = models.CharField(max_length=20,blank=True,validators=[validate_phone])
    role = models.CharField(max_length=20,choices=ROLES,default=CUSTOMER)
    country = models.CharField(max_length=2,choices=COUNTRIES,blank=True,verbose_name='country of origin')
    newsletter = models.BooleanField(default=False,help_text="Agreed to get news by email")
    terms_accepted_at = models.DateTimeField(blank=True,null=True)
    terms_version = models.CharField(max_length=20,blank=True,help_text="The version of the terms and privacy policy they accepted")
    email_confirmed_at = models.DateTimeField(blank=True,null=True)
    objects = UserManager()

    REQUIRED_FIELDS = []
    USERNAME_FIELD = 'email'

    def get_username(self):
        return self.email

    def __str__(self):
        return self.email

    @property
    def display_name(self):
        return self.name or self.email.split('@')[0]

    def open_profile(self):
        """The public profile of an agent, owner or developer, made the first time. Staff approve it.

        An older profile with the same email is taken over, so only call this once the email is confirmed.
        """
        try:
            return self.agent_profile
        except Agent.DoesNotExist:
            pass
        profile = Agent.objects.filter(user=None,email__iexact=self.email).first()
        if profile is None:
            profile = Agent(agent_name=self.display_name,mobile_number=self.phone,email=self.email)
        profile.user = self
        profile.save()
        return profile
