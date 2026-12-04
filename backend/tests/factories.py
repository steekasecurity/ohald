import factory
from apps.users.models import User
from apps.systems.models import System, SystemAccount, SystemUser
from apps.reviews.models import Campaign, Recommendation
from apps.audit.models import Webhook
from apps.systems.models import DataCollectionRequest

class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Faker('email')
    name = factory.Faker('name')
    role = 'ANALYST'

class SystemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = System

    name = factory.Faker('company')
    type = 'SAAS'

class SystemAccountFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SystemAccount

    system = factory.SubFactory(SystemFactory)
    account_id = factory.Faker('uuid4')
    name = factory.Faker('company')

class SystemUserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SystemUser

    system = factory.SubFactory(SystemFactory)
    user_id = factory.Faker('uuid4')
    name = factory.Faker('name')
    email = factory.Faker('email')

class CampaignFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Campaign

    name = factory.Faker('bs')
    total_users = 0

class RecommendationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Recommendation

    campaign = factory.SubFactory(CampaignFactory)
    user = factory.SubFactory(UserFactory)
    access_level = 'admin'
    ai_action = 'REVOKE'

class WebhookFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Webhook

    url = factory.Faker('url')
    events = ['user.created', 'user.deleted']

class DataCollectionRequestFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DataCollectionRequest

    system = factory.SubFactory(SystemFactory)
