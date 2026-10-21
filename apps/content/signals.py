"""Instant publishing: any change to website content clears the API cache and revalidates Next.js."""

from django.db.models.signals import m2m_changed, post_delete, post_save

from apps.companies.models import Company
from apps.core.revalidate import localized_paths, notify_public_change
from apps.portfolio.models import Work, WorkMedia

from .models import BlogCategory, BlogPost, Service, SiteSettings, TeamMember, Testimonial

PUBLIC_MODELS = {
    Service: (('services', 'works', 'home'), lambda obj: localized_paths(f'/services/{obj.slug}')),
    TeamMember: (('team',), None),
    Testimonial: (('testimonials', 'clients', 'home'), None),
    BlogCategory: (('blog',), None),
    BlogPost: (('blog',), lambda obj: localized_paths(f'/blog/{obj.slug}')),
    SiteSettings: (('settings', 'home'), None),
    Company: (('clients', 'works', 'testimonials', 'home'), None),
    Work: (('works', 'services', 'home'), lambda obj: localized_paths(f'/work/{obj.slug}')),
    WorkMedia: (('works',), None),
}


def _make_handler(tags, paths_for):
    def handler(sender, instance, **kwargs):
        paths = paths_for(instance) if paths_for else ()
        notify_public_change(*tags, paths=paths)

    return handler


for _model, (_tags, _paths_for) in PUBLIC_MODELS.items():
    _handler = _make_handler(_tags, _paths_for)
    post_save.connect(_handler, sender=_model, weak=False, dispatch_uid=f'public-save-{_model._meta.label}')
    post_delete.connect(_handler, sender=_model, weak=False, dispatch_uid=f'public-delete-{_model._meta.label}')


def _work_services_changed(sender, instance, action, **kwargs):
    # The serializer sets services after save(), so post_save fires before they change.
    if action in ('post_add', 'post_remove', 'post_clear'):
        notify_public_change('works', 'services', 'home', paths=localized_paths(f'/work/{instance.slug}'))


m2m_changed.connect(_work_services_changed, sender=Work.services.through, weak=False,
                    dispatch_uid='public-work-services')
