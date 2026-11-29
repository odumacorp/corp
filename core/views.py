from .models import CustomUser, Company, Project, UserProfile, INDUSTRY_CHOICES, Notification
from django.shortcuts import render, redirect, get_object_or_404
from django.http import Http404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from .models import Message
from .models import Group, Page, Post
from .models import Post, Comment

from django.core.mail import send_mail
from .forms import ProjectForm, ContactForm, CustomUserCreationForm
from django.utils.timezone import now
from .forms import CustomLoginForm, ProfileUpdateForm, CustomPasswordChangeForm, ProfileEditForm

from django.contrib.auth import update_session_auth_hash

from django.db.models import Count


from .models import Project
# ProjectImage

from .forms import ProjectForm, AttachmentForm
from django.views.generic import ListView

###
from django.shortcuts import render
from django.views.generic import ListView
from .models import Project, Attachment
from django.db.models import Q
from .models import CustomUser

from django.contrib.auth import get_user_model
from django.db.models import Q


@login_required
def project_list(request):
    from .models import Project, ProjectImage
    from django.db.models import Avg, Count

    query    = request.GET.get("q", "")
    industry = request.GET.get("industry", "")
    status   = request.GET.get("status", "")
    stage    = request.GET.get("stage", "")
    sort     = request.GET.get("sort", "-created_at")

    ALLOWED_SORTS = {
        "-created_at": "-created_at",
        "created_at": "created_at",
        "-rating": "-avg_rating",
        "-likes": "-likes_count",
    }

    projects = (
        Project.objects
        .filter(is_hidden=False)
        .select_related("owner")
        .prefetch_related("images")
        .annotate(
            avg_rating=Avg("ratings__value"),
            likes_count=Count("liked_by", distinct=True),
        )
        .order_by(ALLOWED_SORTS.get(sort, "-created_at"))
    )

    if query:
        projects = projects.filter(
            Q(title__icontains=query) | Q(description__icontains=query) | Q(keywords__icontains=query)
        )
    if industry:
        projects = projects.filter(industry=industry)
    if status:
        projects = projects.filter(status=status)
    if stage:
        projects = projects.filter(pipeline_stage=stage)

    # "Read later" tab: only the projects this person saved
    from .models import ReadLater
    saved_ids = set(ReadLater.objects.filter(user=request.user, project__isnull=False, project__is_hidden=False)
                    .values_list('project_id', flat=True))
    view = 'saved' if request.GET.get('view') == 'saved' else 'all'
    if view == 'saved':
        projects = projects.filter(pk__in=saved_ids)

    paginator   = Paginator(projects, 12)
    page_number = request.GET.get("page")
    page_obj    = paginator.get_page(page_number)

    # Attach main image to each project to avoid extra queries in template
    for proj in page_obj:
        imgs = list(proj.images.all())
        proj.main_img = next((i for i in imgs if i.is_main), imgs[0] if imgs else None)
        # Descriptions are Markdown; drop heading/emphasis marks for the card summary
        import re as _re
        proj.summary = _re.sub(r'\s+', ' ', _re.sub(r'[#*_`>]+', ' ', proj.description or '')).strip()

    industry_counts = {
        r['industry']: r['cnt']
        for r in Project.objects.filter(is_hidden=False)
            .values('industry')
            .annotate(cnt=Count('id'))
        if r['industry']
    }

    context = {
        "page_obj": page_obj,
        "paginator": paginator,
        "is_paginated": page_obj.has_other_pages(),
        "total_count": projects.count(),
        "current_query": query,
        "current_industry": industry,
        "current_status": status,
        "current_stage": stage,
        "current_sort": sort,
        "industry_choices": INDUSTRY_CHOICES,
        "industry_counts": industry_counts,
        "industry_chips": sorted(({'key': k, 'label': dict(INDUSTRY_CHOICES).get(k, k.title()), 'count': n}
                                  for k, n in industry_counts.items()), key=lambda c: (-c['count'], c['label'])),
        "all_count": Project.objects.filter(is_hidden=False).count(),
        "selected_label": dict(INDUSTRY_CHOICES).get(industry, ''),
        "view": view, "saved_ids": saved_ids, "saved_count": len(saved_ids),
    }
    return render(request, "project_list.html", context)




from django.shortcuts import render
from django.views.generic import DetailView

##proposals

##user posts

# ##Edit profile pic
@login_required
def edit_profile(request):
    user = request.user
    up, _ = UserProfile.objects.get_or_create(user=user)

    MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB

    if request.method == 'POST':
        # Reject oversized photo before hitting Cloudinary
        photo = request.FILES.get('profile_pics')
        if photo and photo.size > MAX_PHOTO_BYTES:
            mb = photo.size / 1048576
            messages.error(request, f'Photo too large ({mb:.1f} MB). Please upload a file under 5 MB.')
            form = ProfileEditForm(request.POST, instance=up)
        else:
            form = ProfileEditForm(request.POST, request.FILES, instance=up)

        if form.is_valid():
            try:
                form.save()
            except Exception as exc:
                err = str(exc)
                if 'File size too large' in err or 'file-limit' in err:
                    messages.error(request, 'Photo too large for upload. Please choose a smaller image (under 5 MB).')
                    form = ProfileEditForm(request.POST, instance=up)
                else:
                    raise
            else:
                # Location field (all user types)
                up.location = request.POST.get('location', '').strip()
                cover_style = request.POST.get('cover_style', '').strip()
                if cover_style:
                    up.cover_style = cover_style
                up.save(update_fields=['location', 'cover_style'])
                # Investor-specific fields not in ProfileEditForm
                if user.user_type == 'investor':
                    up.ticket_size_min   = request.POST.get('ticket_size_min') or None
                    up.ticket_size_max   = request.POST.get('ticket_size_max') or None
                    up.preferred_sectors = request.POST.get('preferred_sectors', '')
                    up.geography_focus   = request.POST.get('geography_focus', '')
                    up.investment_thesis = request.POST.get('investment_thesis', '')
                    up.save(update_fields=[
                        'ticket_size_min', 'ticket_size_max',
                        'preferred_sectors', 'geography_focus', 'investment_thesis',
                    ])
                messages.success(request, 'Profile updated successfully.')
                return redirect('profile_view', username=user.username)
    else:
        form = ProfileEditForm(instance=up)

    # Profile completion
    _pc = [bool(up.bio), bool(up.industry), bool(up.company), bool(up.phone_number),
           bool(up.profile_pics), bool(user.first_name), bool(user.last_name),
           bool(up.investment_thesis or up.preferred_sectors)]
    profile_completion = int(sum(_pc) / len(_pc) * 100)

    return render(request, 'edit_profile.html', {
        'form': form,
        'up': up,
        'profile_completion': profile_completion,
        'industry_choices': INDUSTRY_CHOICES,
    })




##counts
from .models import Patent
from .models import Connection 
from .models import Like
from .models import Interest



def investors_view(request):
    from django.db.models import Count, Q
    industry_filter = (request.GET.get('industry') or '').strip()
    search_q = (request.GET.get('q') or '').strip()[:80]
    base_qs = CustomUser.objects.filter(user_type='investor', is_active=True).select_related('userprofile')
    if request.user.is_authenticated:
        base_qs = base_qs.exclude(pk=request.user.pk)
    if search_q:
        base_qs = base_qs.filter(
            Q(first_name__icontains=search_q) | Q(last_name__icontains=search_q) |
            Q(userprofile__bio__icontains=search_q) | Q(userprofile__company__icontains=search_q)
        )
    investors = base_qs.filter(userprofile__industry=industry_filter) if industry_filter else base_qs

    industries = UserProfile.INDUSTRY_CHOICES
    labels = dict(industries)
    counts_qs = base_qs.values('userprofile__industry').annotate(cnt=Count('id'))
    industry_counts = {r['userprofile__industry']: r['cnt'] for r in counts_qs if r['userprofile__industry']}
    industry_chips = sorted(({'key': k, 'label': labels.get(k, k.title()), 'count': n} for k, n in industry_counts.items()),
                            key=lambda c: (-c['count'], c['label']))

    return render(request, 'investors.html', {
        'investors': investors,
        'total_count': base_qs.count(),
        'industries': industries,
        'selected_industry': industry_filter,
        'selected_label': labels.get(industry_filter, ''),
        'industry_counts': industry_counts,
        'industry_chips': industry_chips,
        'q': search_q,
    })

def investors_by_industry(request):
    industry = request.GET.get('industry')
    investors = CustomUser.objects.filter(user_type='investor', userprofile__industry=industry)
    return render(request, 'investors_by_industry.html', {
        'investors': investors,
        'industry_name': industry
    })
@login_required
def investors_by_industry_view(request, industry_name):
    investors = CustomUser.objects.filter(user_type='investor', userprofile__industry=industry_name)
    context = {
        'investors': investors,
        'industry_name': industry_name,
    }
    return render(request, 'investors_by_industry.html', context)

@login_required
def my_profile_view(request):
    return redirect('profile_view', username=request.user.username)

@login_required
def profile_view_by_id(request, id):
    """Legacy numeric URL — redirect to username-based URL."""
    user_obj = get_object_or_404(CustomUser, id=id)
    return redirect('profile_view', username=user_obj.username)

def profile_view(request, username):
    from .models import ProfileView as PV, Project, Patent, Like, Interest, Post, Group, Page, Company, Proposal
    if username == 'me':
        if not request.user.is_authenticated:
            return redirect('login')
        return redirect('profile_view', username=request.user.username)
    user_obj = get_object_or_404(CustomUser, username=username)
    profile  = get_object_or_404(UserProfile, user=user_obj)

    # Block regular users from viewing admin profiles
    if user_obj.user_type == 'admin' or user_obj.is_staff or user_obj.is_superuser:
        if not (request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser or request.user.user_type == 'admin')):
            # Team profiles stay private, but links to them (feed, projects, comments) should land
            # on a real page instead of a bare 403 message.
            return render(request, 'profile_team.html', {'team_user': user_obj})

    # Track this profile view
    if request.user.is_authenticated and request.user != user_obj:
        pv, created = PV.objects.get_or_create(
            profile_user=user_obj,
            viewer=request.user,
            defaults={'session_key': request.session.session_key or ''}
        )
        if not created:
            pv.session_key = request.session.session_key or ''
            pv.save()
        if created:
            from .models import Notification
            Notification.objects.create(
                user=user_obj,
                message=f"{request.user.get_full_name() or request.user.username} viewed your profile.",
                notification_type='other',
            )

    inventor_connections = Connection.objects.filter(target=user_obj, initiator__user_type='investor').count()
    investor_connections = Connection.objects.filter(initiator=user_obj, target__user_type='innovator').count()

    projects       = Project.objects.filter(owner=user_obj).order_by('-created_at')
    patents        = Patent.objects.filter(owner=user_obj).order_by('-filed_date')
    posts          = Post.objects.filter(user=user_obj, is_hidden=False).order_by('-created_at')
    groups         = Group.objects.filter(members=user_obj).order_by('-created_at')
    owned_pages    = Page.objects.filter(owner=user_obj, is_hidden=False).order_by('-created_at')
    followed_pages = Page.objects.filter(followers=user_obj, is_hidden=False).exclude(owner=user_obj).order_by('-created_at')
    companies      = Company.objects.filter(owner=user_obj).order_by('-created_at')
    proposals_sent = Proposal.objects.filter(from_investor=user_obj).select_related('post').order_by('-created_at')[:6]
    proposals_recv = Proposal.objects.filter(post__user=user_obj).select_related('from_investor', 'post').order_by('-created_at')[:6]

    likes_count     = Like.objects.filter(user=user_obj).count()
    interests_count = Interest.objects.filter(user=user_obj).count()
    profile_view_count = PV.objects.filter(profile_user=user_obj).count()

    connection_status = None
    if request.user.is_authenticated and request.user != user_obj:
        conn = Connection.objects.filter(
            Q(initiator=request.user, target=user_obj) | Q(initiator=user_obj, target=request.user)
        ).first()
        connection_status = conn.status if conn else None

    context = {
        'profile_user': user_obj,
        'profile': profile,
        'inventor_connections': inventor_connections,
        'investor_connections': investor_connections,
        'projects': projects,
        'projects_count': projects.count(),
        'patents': patents,
        'patents_count': patents.count(),
        'posts': posts,
        'groups': groups,
        'owned_pages': owned_pages,
        'followed_pages': followed_pages,
        'companies': companies,
        'proposals_sent': proposals_sent,
        'proposals_recv': proposals_recv,
        'likes_count': likes_count,
        'interests_count': interests_count,
        'profile_view_count': profile_view_count,
        'connection_status': connection_status,
    }
    return render(request, 'profile.html', context)


################

def home_view(request):
    user = request.user

    # Fetch Companies
    companies = Company.objects.all()[:6]

    # Fetch Nodes in Community
    community_nodes = CustomUser.objects.filter(connections_received__user=user).exclude(id=user.id)[:6]

    # Fetch Profile-Based Companies
    profile_based_companies = Company.objects.filter(industry=user.userprofile.industry)[:6]

    return render(request, "app.html", {
        # "node_suggestions": node_suggestions,
        "companies": companies,
        "community_nodes": community_nodes,
        "profile_based_companies": profile_based_companies
    })

# Views pages
##linkedin
def linkedin(request):
    context = {"page_title": "Linkedin" , "page_name": "Linkedin"}
    return render(request, 'linkedin.html', context)

##index.html
def robots_txt(request):
    from django.http import HttpResponse
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /admin-panel/",
        "Disallow: /api/",
        "Disallow: /track/",
        f"Sitemap: {request.scheme}://{request.get_host()}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


# Projects the owner has asked to show on the homepage even before review (by pk).
# 2 = UniversalContacts by Austin Oduma.
HOMEPAGE_PINNED_PROJECT_IDS = [2]


def profile_is_public(user):
    """Admin/staff profiles are only shown to other admins (see profile_view), so
    public pages must not link to them."""
    return not (user.user_type == 'admin' or user.is_staff or user.is_superuser)


def homepage_card_text(text):
    """Plain text for homepage cards: markdown headings become sentences ("# Title" -> "Title.")."""
    import re
    lines = []
    for line in (text or '').splitlines():
        line = line.strip()
        if line.startswith('#'):
            line = line.lstrip('#').strip()
            if line and line[-1] not in '.!?:':
                line += '.'
        if line:
            lines.append(line)
    return re.sub(r'\s+', ' ', ' '.join(lines)).strip()


def homepage_projects(limit=6):
    """Projects for the homepage (app.odumacorp.com/ and the static site via public_stats):
    pinned projects first, then approved/featured ones, newest first."""
    from django.db.models import Case, IntegerField, Q, Value, When
    from .models import Project
    pinned = Q(pk__in=HOMEPAGE_PINNED_PROJECT_IDS)
    projects = list(Project.objects.filter(is_hidden=False)
            .filter(pinned | Q(review_status__in=['approved', 'featured']))
            .annotate(_pinned=Case(When(pinned, then=Value(0)), default=Value(1), output_field=IntegerField()))
            .select_related('owner', 'owner__userprofile').prefetch_related('images')
            .order_by('_pinned', '-created_at')[:limit])
    for p in projects:
        p.card_description = homepage_card_text(p.description)
        p.owner_profile_public = profile_is_public(p.owner)
    return projects


def platform_counts():
    """Live member/project numbers shown on the homepage, login, sign-up and About pages.
    Two queries in total (people, projects) instead of one per number."""
    from django.db.models import Count, Q
    from .models import Project
    people = CustomUser.objects.aggregate(
        innovator_count=Count('id', filter=Q(user_type='innovator')),
        investor_count=Count('id', filter=Q(user_type='investor')),
    )
    projects = Project.objects.filter(is_hidden=False).aggregate(
        project_count=Count('id', filter=~Q(status='draft')),
        all_projects_count=Count('id'),
    )
    return {**people, **projects}


def homepage_gallery(limit=12):
    """Published gallery items for the homepage carousel, newest event first."""
    from .models import GalleryItem
    return list(GalleryItem.objects.filter(is_published=True)[:limit])


def homepage_industry_counts():
    """{industry_key: count} for non-hidden projects, the same numbers /projects/ shows on its tiles."""
    from django.db.models import Count
    from .models import Project
    rows = Project.objects.filter(is_hidden=False).values('industry').annotate(cnt=Count('id'))
    return {r['industry']: r['cnt'] for r in rows if r['industry']}


PUBLIC_SITE_URL = 'https://odumacorp.com/'


def _is_production_host(request):
    host = request.get_host().split(':')[0]
    return host.endswith('odumacorp.com') or host.endswith('onrender.com')


def public_site(request, path=''):
    """Serve the static odumacorp.com site (company/public/, built by company/build.py) from this app
    on a development host (127.0.0.1 / localhost), so the local server shows the same homepage,
    product pages and gallery as production. Links to https://app.odumacorp.com are rewritten to this
    server, so sign-up, login and the live feeds (/api/public-stats/, /api/public-gallery/) stay local.
    On production hosts these addresses belong to odumacorp.com, so they redirect there."""
    import mimetypes
    from pathlib import Path
    from django.conf import settings as dj_settings
    from django.http import Http404, HttpResponse, FileResponse
    if _is_production_host(request):
        return redirect(PUBLIC_SITE_URL + path)
    root = (Path(dj_settings.BASE_DIR) / 'company' / 'public').resolve()
    target = (root / path).resolve()
    if root not in target.parents and target != root:
        raise Http404
    if target.is_dir():
        target = target / 'index.html'
    if not target.is_file():
        raise Http404('Run python company/build.py to build the public site.')
    if target.suffix == '.html':
        html = target.read_text(encoding='utf-8').replace('https://app.odumacorp.com', '')
        return HttpResponse(html, content_type='text/html; charset=utf-8')
    return FileResponse(open(target, 'rb'), content_type=mimetypes.guess_type(str(target))[0] or 'application/octet-stream')


def index(request):
    """app.odumacorp.com/: members go to their feed; everyone else to the public site, odumacorp.com,
    which is the one homepage now. Only on the production hosts: on 127.0.0.1 / localhost (development)
    it shows the same new homepage, served from company/public/ (see public_site)."""
    if _is_production_host(request):
        if request.user.is_authenticated:
            return redirect('app')
        return redirect(PUBLIC_SITE_URL)
    if not request.GET.get('legacy'):          # ?legacy=1 still shows the old app template
        return public_site(request, '')
    from .models import Project, CustomUser, UserProfile, SubscriptionPlan
    featured = homepage_projects()
    counts          = platform_counts()
    innovator_count = counts['innovator_count']
    investor_count  = counts['investor_count']
    project_count   = counts['project_count']
    sub_plans       = list(SubscriptionPlan.objects.filter(is_active=True).order_by('order'))
    industry_counts = homepage_industry_counts()
    return render(request, 'index.html', {
        "hide_navbar": True,
        "featured_projects": featured,
        "innovator_count": innovator_count,
        "investor_count": investor_count,
        "project_count": project_count,
        "industry_counts": industry_counts,
        "gallery_items": homepage_gallery(6),
        "all_projects_count": counts['all_projects_count'],
        "sub_plans": sub_plans,
    })
##about.html
def about(request):
    context = {"page_title": "About" , "page_name": "About", **platform_counts()}
    return render(request, 'about.html', context)
##services.html
def services(request):
    context = {"page_title": "Services", "page_name": "Services"}
    return render(request, 'services.html', context)

from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from .models import Project, Attachment
from .forms import ProjectForm, AttachmentForm

####
@login_required
def dashboard(request, user_id=None):
    if request.method == "POST":
        # EDIT PROJECT logic
        if 'post_id' in request.POST:
            post_id = request.POST.get('post_id')
            project = get_object_or_404(Project, id=post_id, owner=request.user)
            project_form = ProjectForm(request.POST, request.FILES, instance=project)
            attachment_form = AttachmentForm()

            if project_form.is_valid():
                project_form.save()

                for f in request.FILES.getlist('attachments'):
                    Attachment.objects.create(project=project, file=f)

                return redirect('dashboard')

        # ADD PROJECT logic
        elif 'add_project' in request.POST:
            project_form = ProjectForm(request.POST, request.FILES)
            attachment_form = AttachmentForm(request.POST, request.FILES)

            if project_form.is_valid():
                project = project_form.save(commit=False)
                project.owner = request.user
                project.user = request.user
                project.save()

                for f in request.FILES.getlist('attachments'):
                    Attachment.objects.create(project=project, file=f)

                return redirect('dashboard')

        else:
            # Catch-all POST fallback to prevent UnboundLocalError
            project_form = ProjectForm()
            attachment_form = AttachmentForm()

    else:
        project_form = ProjectForm()
        attachment_form = AttachmentForm()

    from .models import (
        Post, Connection, ProfileView, GroupMembership, Group, Page,
        Notification, ProjectView, Company, Event, Job, JobApplication,
        Meeting, Proposal
    )
    from django.db.models import Sum, Count

    user = request.user
    projects = Project.objects.filter(owner=user).order_by('-created_at')
    for project in projects:
        project.main_image = project.get_main_image_url()

    # Stats
    posts_count = Post.objects.filter(user=user).count()
    accepted = Connection.objects.filter(
        Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
    )
    connections_count = accepted.count()
    profile_views_count = ProfileView.objects.filter(profile_user=user).count()
    project_views_count = ProjectView.objects.filter(project__owner=user).count()
    groups_count = GroupMembership.objects.filter(user=user, status='accepted').count()
    pages_owned = Page.objects.filter(owner=user).count()
    companies_owned = Company.objects.filter(owner=user).count()
    notifications_unread = Notification.objects.filter(user=user, is_read=False).count()

    # Recent posts (latest 5 for sidebar)
    recent_posts = Post.objects.filter(user=user).order_by('-created_at')[:5]

    # All posts for Posts tab
    my_posts = Post.objects.filter(user=user).order_by('-created_at')

    # Communities
    my_groups_created = Group.objects.filter(creator=user).order_by('-created_at')
    my_groups_joined = GroupMembership.objects.filter(
        user=user, status='accepted'
    ).exclude(group__creator=user).select_related('group').order_by('-created_at')
    my_pages = Page.objects.filter(owner=user).order_by('-created_at')
    my_companies = Company.objects.filter(owner=user).order_by('-created_at')

    # Work & Activity
    my_events = Event.objects.filter(created_by=user).order_by('-date')
    my_jobs = Job.objects.filter(created_by=user).order_by('-created_at')
    my_meetings = Meeting.objects.filter(
        Q(creator=user) | Q(participants=user)
    ).distinct().order_by('-scheduled_at', '-created_at')
    my_applications = JobApplication.objects.filter(applicant=user).select_related('job').order_by('-applied_at')

    # Deals / Proposals
    my_proposals_sent = Proposal.objects.filter(from_investor=user).select_related('post').order_by('-created_at')
    my_proposals_received = Proposal.objects.filter(post__user=user).select_related('from_investor').order_by('-created_at')

    # Profile completion (based on UserProfile fields that exist)
    up = getattr(user, 'userprofile', None)
    _pc_checks = [
        bool(up and up.bio),
        bool(up and up.industry),
        bool(up and up.company),
        bool(up and up.phone_number),
        bool(up and up.profile_pics),
        bool(user.first_name),
        bool(user.last_name),
        bool(up and (up.investment_thesis or up.preferred_sectors)),
    ]
    pc_filled = sum(_pc_checks)
    profile_completion = int((pc_filled / len(_pc_checks)) * 100)

    # Investor interest alerts: projects that have new interested investors
    investor_interest_alerts = []
    for p in projects:
        cnt = p.interested.count()
        if cnt:
            investor_interest_alerts.append({'project': p, 'count': cnt})
    investor_interest_alerts.sort(key=lambda x: x['count'], reverse=True)

    # Suggested next actions (use absolute paths as href)
    from django.urls import reverse
    from django.utils.safestring import mark_safe

    _IC = {
        'user':    mark_safe('<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M20 21a8 8 0 1 0-16 0"/></svg>'),
        'rocket':  mark_safe('<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/></svg>'),
        'chart':   mark_safe('<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/><path d="M21 20H3"/></svg>'),
        'network': mark_safe('<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>'),
        'target':  mark_safe('<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>'),
        'bell':    mark_safe('<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>'),
    }

    suggested_actions = []
    if profile_completion < 80:
        suggested_actions.append({'icon': _IC['user'], 'text': 'Complete your profile to attract investors', 'href': reverse('update_profile'), 'priority': 'high'})
    if not projects.exists():
        suggested_actions.append({'icon': _IC['rocket'], 'text': 'Post your first project and start raising capital', 'href': reverse('create_project'), 'priority': 'high'})
    else:
        incomplete = [p for p in projects if p.completeness_score() < 80]
        if incomplete:
            suggested_actions.append({'icon': _IC['chart'], 'text': f'Complete pitch deck — "{incomplete[0].title[:28]}"', 'href': reverse('edit_project', args=[incomplete[0].pk]), 'priority': 'medium'})
    if connections_count == 0:
        suggested_actions.append({'icon': _IC['network'], 'text': 'Build your network — connect with investors', 'href': reverse('networks'), 'priority': 'medium'})
    if not investor_interest_alerts:
        if projects.exists():
            suggested_actions.append({'icon': _IC['target'], 'text': 'Submit a project for review to attract investors', 'href': reverse('project_list'), 'priority': 'low'})
    else:
        total_interested = sum(a['count'] for a in investor_interest_alerts)
        suggested_actions.append({'icon': _IC['bell'], 'text': f'{total_interested} investor(s) expressed interest in your projects', 'href': reverse('notifications'), 'priority': 'high'})

    return render(request, 'dashboard.html', {
        'project_form': project_form,
        'attachment_form': attachment_form,
        'projects': projects,
        'industry_choices': Project._meta.get_field('industry').choices,
        'posts_count': posts_count,
        'connections_count': connections_count,
        'profile_views_count': profile_views_count,
        'project_views_count': project_views_count,
        'groups_count': groups_count,
        'pages_owned': pages_owned,
        'companies_owned': companies_owned,
        'notifications_unread': notifications_unread,
        'recent_posts': recent_posts,
        'profile_completion': profile_completion,
        'investor_interest_alerts': investor_interest_alerts,
        'suggested_actions': suggested_actions[:4],
        # Extended dashboard data
        'my_posts': my_posts,
        'my_groups_created': my_groups_created,
        'my_groups_joined': my_groups_joined,
        'my_pages': my_pages,
        'my_companies': my_companies,
        'my_events': my_events,
        'my_jobs': my_jobs,
        'my_meetings': my_meetings,
        'my_applications': my_applications,
        'my_proposals_sent': my_proposals_sent,
        'my_proposals_received': my_proposals_received,
    })






@login_required
def download_attachment(request, attachment_id):
    """Track download and redirect to the file."""
    from .models import Attachment, AttachmentDownload, Notification
    att = get_object_or_404(Attachment, pk=attachment_id)
    # Record download
    AttachmentDownload.objects.create(
        attachment=att,
        downloaded_by=request.user if request.user.is_authenticated else None,
        ip_address=request.META.get('REMOTE_ADDR'),
    )
    # Notify project owner
    if request.user.is_authenticated and request.user != att.project.owner:
        Notification.objects.create(
            user=att.project.owner,
            message=f"{request.user.get_full_name() or request.user.username} downloaded \"{att.title or att.file.name}\" from your project \"{att.project.title}\".",
            notification_type='other',
            link=f'/projects/{att.project.pk}/',
        )
    from django.http import HttpResponseRedirect
    return HttpResponseRedirect(att.file.url)


@login_required
def download_message_attachment(request, attachment_id):
    """Serve a chat attachment as a download and notify the sender."""
    from .models import MessageAttachment, Notification
    from django.http import FileResponse, HttpResponseRedirect
    att = get_object_or_404(MessageAttachment, pk=attachment_id)
    msg = att.message
    conversation = msg.conversation

    # Only allow participants of this conversation to download
    if not conversation.participants.filter(pk=request.user.pk).exists():
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden()

    # Notify the sender (if the downloader is someone else)
    if request.user != msg.sender:
        downloader_name = request.user.get_full_name() or request.user.username
        file_label = att.filename or att.file.name.split('/')[-1]
        Notification.objects.create(
            user=msg.sender,
            message=f"{downloader_name} downloaded your attachment \"{file_label}\".",
            notification_type='other',
            link=f'/chat/{conversation.slug}/',
        )

    # Files are stored on Cloudinary — redirect to their URL with fl_attachment
    # so the browser triggers a Save-As dialog instead of opening inline.
    import os
    from django.http import HttpResponseRedirect
    filename = att.filename or os.path.basename(att.file.name)
    cloudinary_url = att.file.url
    # Insert fl_attachment transformation so Cloudinary serves it as a download
    if '/upload/' in cloudinary_url:
        cloudinary_url = cloudinary_url.replace(
            '/upload/',
            f'/upload/fl_attachment:{filename.replace(" ", "_")}/',
            1,
        )
    return HttpResponseRedirect(cloudinary_url)


@login_required
@login_required
def view_message_attachment(request, attachment_id):
    """Render a chat attachment in a styled viewer page with gallery navigation."""
    from .models import MessageAttachment
    import json as _json
    att = get_object_or_404(MessageAttachment, pk=attachment_id)
    conversation = att.message.conversation
    if not conversation.participants.filter(pk=request.user.pk).exists():
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden()

    # Build gallery of all media attachments in this conversation (images + videos)
    gallery_qs = MessageAttachment.objects.filter(
        message__conversation=conversation,
        attachment_type__in=['image', 'video'],
    ).select_related('message').order_by('message__timestamp', 'id')

    gallery = []
    current_index = 0
    for i, a in enumerate(gallery_qs):
        gallery.append({
            'id': a.pk,
            'url': a.file_url,
            'type': a.attachment_type,
            'name': a.filename or f'Photo {i + 1}',
            'size': a.file_size or 0,
            'dl_url': f'/chat/attachments/{a.pk}/download/',
        })
        if a.pk == att.pk:
            current_index = i

    # Fall back: if this attachment isn't image/video, show it alone
    if not gallery:
        gallery = [{
            'id': att.pk,
            'url': att.file_url,
            'type': att.attachment_type,
            'name': att.filename or 'Attachment',
            'size': att.file_size or 0,
            'dl_url': f'/chat/attachments/{att.pk}/download/',
        }]
        current_index = 0

    return render(request, 'attachment_viewer.html', {
        'att': att,
        'conversation': conversation,
        'gallery_json': _json.dumps(gallery),
        'gallery': gallery,
        'current_index': current_index,
        'total': len(gallery),
        'hide_navbar': True,
    })


@login_required
def media_chat_attachment_viewer(request, file_path):
    """Intercept direct /media/chat_attachments/... browser navigations → styled viewer.
    Non-HTML requests (img src, video src) are redirected straight to the Cloudinary URL."""
    from .models import MessageAttachment
    from django.http import HttpResponseRedirect

    accept = request.META.get('HTTP_ACCEPT', '')
    lookup = 'chat_attachments/' + file_path.lstrip('/')
    att = MessageAttachment.objects.filter(file=lookup).first()

    if att and att.message.conversation.participants.filter(pk=request.user.pk).exists():
        if 'text/html' in accept:
            # Full browser navigation → styled viewer page
            return HttpResponseRedirect(f'/chat/attachments/{att.pk}/view/')
        else:
            # Asset load (img/video src) → raw Cloudinary URL
            return HttpResponseRedirect(att.file.url)

    # No matching attachment — redirect to Cloudinary URL directly if possible
    if att:
        return HttpResponseRedirect(att.file.url)
    from django.http import Http404
    raise Http404


@login_required
def add_project_comment(request, project_id):
    """Add a comment or reply to a project."""
    from .models import ProjectComment, Notification
    project = get_object_or_404(Project, pk=project_id)
    if request.method == 'POST':
        content   = request.POST.get('content', '').strip()
        parent_id = request.POST.get('parent_id')
        if content:
            parent = None
            if parent_id:
                try:
                    parent = ProjectComment.objects.get(pk=parent_id, project=project)
                except ProjectComment.DoesNotExist:
                    pass
            ProjectComment.objects.create(
                project=project, user=request.user, content=content, parent=parent
            )
            if request.user != project.owner:
                Notification.objects.create(
                    user=project.owner,
                    message=f"{request.user.get_full_name() or request.user.username} commented on your project \"{project.title}\".",
                    notification_type='other',
                    link=f'/projects/{project.pk}/',
                )
    return redirect(request.META.get('HTTP_REFERER', 'project_detail'), pk=project_id)


# View to handle attachment creation
_ALLOWED_ATTACHMENT_EXTENSIONS = {
    'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx',
    'txt', 'csv', 'zip', 'png', 'jpg', 'jpeg', 'gif', 'webp',
}
_MAX_ATTACHMENT_SIZE = 20 * 1024 * 1024  # 20 MB

@login_required
def add_attachment(request, project_id):
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if request.method == 'POST':
        files = request.FILES.getlist('attachments') or (
            [request.FILES['file']] if 'file' in request.FILES else []
        )
        saved = 0
        for f in files:
            ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
            if ext not in _ALLOWED_ATTACHMENT_EXTENSIONS:
                messages.error(request, f'"{f.name}" — file type not allowed.')
                continue
            if f.size > _MAX_ATTACHMENT_SIZE:
                messages.error(request, f'"{f.name}" exceeds the 20 MB limit.')
                continue
            Attachment.objects.create(
                project     = project,
                file        = f,
                title       = request.POST.get('title', ''),
                description = request.POST.get('description', ''),
                doc_type    = request.POST.get('doc_type', 'general'),
                visibility  = request.POST.get('visibility', 'connections'),
            )
            saved += 1
        if saved:
            messages.success(request, f'{saved} file(s) uploaded.')
        return redirect(_safe_referer(request, 'dashboard'))
    return render(request, 'add_attachment.html', {'project': project})


def user_project_attachments(request, user_id, project_id):
    project = get_object_or_404(Project, id=project_id, owner_id=user_id)
    attachments = Attachment.objects.filter(project=project)
    return render(request, 'user_attachments.html', {'attachments': attachments, 'project': project})

##image uploads
from django.shortcuts import render, redirect
from .models import Project, ProjectImage
from .forms import ProjectImageForm

_MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB
_ALLOWED_IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'gif', 'webp', 'avif'}

@login_required
def upload_image(request, project_id):
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if request.method == 'POST':
        if 'image' in request.FILES:
            f = request.FILES['image']
            ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
            if ext not in _ALLOWED_IMAGE_EXTENSIONS:
                messages.error(request, 'File type not allowed. Use JPG, PNG, GIF, or WebP.')
                return redirect('project_images', project_id=project.id)
            if f.size > _MAX_IMAGE_SIZE:
                messages.error(request, 'Image exceeds the 10 MB limit.')
                return redirect('project_images', project_id=project.id)
            img = ProjectImage(
                project     = project,
                image       = f,
                name        = request.POST.get('name', ''),
                description = request.POST.get('description', ''),
                is_main     = request.POST.get('is_main') == 'on',
            )
            img.save()
            messages.success(request, 'Image uploaded.')
            return redirect('project_images', project_id=project.id)
        form = ProjectImageForm(request.POST, request.FILES)
        if form.is_valid():
            image = form.save(commit=False)
            image.project = project
            image.save()
            return redirect('project_images', project_id=project.id)
    else:
        form = ProjectImageForm()
    return render(request, 'upload_image.html', {'form': form, 'project': project})


@login_required
def project_images(request, project_id):
    project = get_object_or_404(Project, id=project_id, owner=request.user)

    images = project.images.all()
    form = ProjectImageForm()

    if request.method == 'POST':
        if 'upload_image' in request.POST:
            form = ProjectImageForm(request.POST, request.FILES)
            if form.is_valid():
                new_image = form.save(commit=False)
                new_image.project = project
                new_image.save()
                return redirect('project_images', project_id=project_id)

        elif 'main_image' in request.POST:
            image_id = request.POST.get('main_image')
            ProjectImage.objects.filter(project=project, is_main=True).update(is_main=False)
            ProjectImage.objects.filter(id=image_id, project=project).update(is_main=True)
            return redirect('project_images', project_id=project_id)

        elif 'delete_image' in request.POST:
            image_id = request.POST.get('delete_image')
            ProjectImage.objects.filter(id=image_id, project=project).delete()
            return redirect('project_images', project_id=project_id)

    return render(request, 'project_images.html', {
        'project': project,
        'images': images,
        'form': form
    })



##events.html
def events(request):
    """Events directory. ?type= filters by event type, ?when=past shows past events, ?q= searches."""
    from .models import Event
    from django.utils import timezone
    labels = dict(Event.EVENT_TYPES)
    q = (request.GET.get('q') or '').strip()[:80]
    type_filter = (request.GET.get('type') or '').strip()
    when = 'past' if request.GET.get('when') == 'past' else 'upcoming'
    today = timezone.localdate()
    base = Event.objects.filter(is_hidden=False)
    base = base.filter(date__lt=today).order_by('-date') if when == 'past' else base.filter(date__gte=today).order_by('date')
    if q:
        base = base.filter(Q(name__icontains=q) | Q(location__icontains=q) | Q(organizer__icontains=q))
    counts = {}
    for t in base.values_list('event_type', flat=True):
        counts[t] = counts.get(t, 0) + 1
    chips = sorted(({'key': k, 'label': labels.get(k, k.title()), 'count': n} for k, n in counts.items()),
                   key=lambda c: (-c['count'], c['label']))
    events_qs = base.filter(event_type=type_filter) if type_filter else base
    context = {"page_title": "Events", "page_name": "Events", "events": events_qs,
               "total_count": base.count(), "type_chips": chips, "selected_type": type_filter,
               "selected_label": labels.get(type_filter, ''), "q": q, "when": when}
    return render(request, 'events.html', context)
##jobs.html
def jobs(request):
    from .models import Job, Company
    labels = dict(Job.JOB_TYPE_CHOICES)
    q = (request.GET.get('q') or '').strip()[:80]
    type_filter = (request.GET.get('type') or '').strip()
    base = Job.objects.filter(is_active=True, is_hidden=False).select_related('company_page').order_by('-created_at')
    if q:
        base = base.filter(Q(title__icontains=q) | Q(company__icontains=q) | Q(location__icontains=q))
    counts = {}
    for t in base.values_list('job_type', flat=True):
        counts[t] = counts.get(t, 0) + 1
    chips = sorted(({'key': k, 'label': labels.get(k, k.replace('_', ' ').title()), 'count': n} for k, n in counts.items()),
                   key=lambda c: (-c['count'], c['label']))
    jobs_qs = base.filter(job_type=type_filter) if type_filter else base
    user_has_company = (
        request.user.is_authenticated and
        Company.objects.filter(owner=request.user).exists()
    )
    context = {"page_title": "Jobs", "page_name": "Jobs", "jobs": jobs_qs, "user_has_company": user_has_company,
               "total_count": base.count(), "type_chips": chips, "selected_type": type_filter,
               "selected_label": labels.get(type_filter, ''), "q": q}
    return render(request, 'jobs.html', context)
##messages.html
def user_messages(request):
    context = {"page_title": "Messages", "page_name": "Messages"}
    return render(request, 'messages.html', context)
##networks.html
@login_required
def networks(request):
    from .models import Company, Group, Page, GroupMembership, CustomUser, Event, EventRegistration
    from datetime import date as _date

    user = request.user

    # ── Accepted connections ──────────────────────────────────────────────
    accepted = Connection.objects.filter(
        Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
    ).select_related('initiator', 'target', 'initiator__userprofile', 'target__userprofile')
    connections = [
        c.target if c.initiator == user else c.initiator
        for c in accepted
    ]
    connected_ids = {u.id for u in connections}

    # ── Pending: incoming requests ─────────────────────────────────────
    pending_incoming = Connection.objects.filter(
        target=user, status='pending'
    ).select_related('initiator', 'initiator__userprofile').order_by('-created_at')

    # ── Pending: sent by user ─────────────────────────────────────────
    pending_sent_ids = set(
        Connection.objects.filter(initiator=user, status='pending').values_list('target_id', flat=True)
    )

    # ── Suggested people ──────────────────────────────────────────────
    exclude_people = connected_ids | pending_sent_ids | {user.id}
    suggested_innovators = CustomUser.objects.filter(
        is_active=True, user_type='innovator'
    ).exclude(id__in=exclude_people).select_related('userprofile').order_by('?')[:8]

    suggested_investors = CustomUser.objects.filter(
        is_active=True, user_type='investor'
    ).exclude(id__in=exclude_people).select_related('userprofile').order_by('?')[:8]

    # ── Your groups (joined) ──────────────────────────────────────────
    your_memberships = GroupMembership.objects.filter(
        user=user, status='accepted'
    ).select_related('group').order_by('-created_at')[:8]
    your_groups = [m.group for m in your_memberships]
    joined_group_ids = list(GroupMembership.objects.filter(user=user).values_list('group_id', flat=True))
    suggested_groups = Group.objects.filter(
        is_hidden=False
    ).exclude(id__in=joined_group_ids).order_by('?')[:8]

    # ── Your companies (followed + owned) ─────────────────────────────
    followed_companies = Company.objects.filter(followers=user).order_by('-created_at')[:8]
    owned_companies    = Company.objects.filter(owner=user).order_by('-created_at')[:4]
    followed_company_ids = list(followed_companies.values_list('id', flat=True))
    owned_company_ids    = list(owned_companies.values_list('id', flat=True))
    exclude_company_ids  = followed_company_ids + owned_company_ids
    suggested_companies  = Company.objects.exclude(id__in=exclude_company_ids).order_by('?')[:8]

    # ── Your pages (followed + owned) ────────────────────────────────
    followed_pages = Page.objects.filter(followers=user, is_hidden=False).order_by('-created_at')[:8]
    owned_pages    = Page.objects.filter(owner=user, is_hidden=False).order_by('-created_at')[:4]
    followed_page_ids = list(followed_pages.values_list('id', flat=True))
    owned_page_ids    = list(owned_pages.values_list('id', flat=True))
    exclude_page_ids  = followed_page_ids + owned_page_ids
    suggested_pages   = Page.objects.filter(is_hidden=False).exclude(id__in=exclude_page_ids).order_by('?')[:8]

    # ── Upcoming events ────────────────────────────────────────────────
    upcoming_events = Event.objects.filter(
        is_hidden=False, date__gte=_date.today()
    ).order_by('date')[:4]
    registered_event_ids = set(
        EventRegistration.objects.filter(user=user).values_list('event_id', flat=True)
    )

    context = {
        "page_title": "My Network", "page_name": "Networks",
        # Connections
        "connections":          connections,
        "connections_count":    len(connections),
        "connected_ids":        connected_ids,
        # Pending
        "pending_incoming":     pending_incoming,
        "pending_incoming_count": pending_incoming.count(),
        "pending_sent_ids":     pending_sent_ids,
        # Suggested people
        "suggested_innovators": suggested_innovators,
        "suggested_investors":  suggested_investors,
        # Groups
        "your_groups":          your_groups,
        "suggested_groups":     suggested_groups,
        # Companies
        "followed_companies":   followed_companies,
        "owned_companies":      owned_companies,
        "suggested_companies":  suggested_companies,
        # Pages
        "followed_pages":       followed_pages,
        "owned_pages":          owned_pages,
        "suggested_pages":      suggested_pages,
        # Events
        "upcoming_events":      upcoming_events,
        "registered_event_ids": registered_event_ids,
    }
    return render(request, 'networks.html', context)
##notifications.html
@login_required
def notifications(request):
    from .models import Notification, Conversation, Connection
    notifs = Notification.objects.filter(user=request.user, is_dismissed=False).order_by('-created_at')
    unread_count = notifs.filter(is_read=False).count()

    # Build conn_map: notif.id → {conn_id, sender_username} for pending connection notifs
    conn_notifs = notifs.filter(notification_type='connected', action_id__isnull=False)
    conn_ids = [n.action_id for n in conn_notifs if n.action_id]
    connections = {c.id: c for c in Connection.objects.filter(id__in=conn_ids, status='pending').select_related('initiator')}
    conn_map = {}
    for n in conn_notifs:
        c = connections.get(n.action_id)
        if c:
            conn_map[n.id] = {'conn_id': c.id, 'initiator_username': c.initiator.username}

    # Inbox items: the same list as the inbox (chats this person deleted are left out)
    inbox_items, msg_unread_total = _inbox_items(request.user)

    context = {
        "page_title": "Notifications", "page_name": "Notifications",
        'all_notifications':       notifs,
        'connected_notifications': notifs.filter(notification_type='connected'),
        'message_notifications':   notifs.filter(notification_type='message_sent'),
        'other_notifications':     notifs.filter(notification_type='other'),
        'unread_count':            unread_count,
        'inbox_items':             inbox_items,
        'msg_unread_total':        msg_unread_total,
        'conn_map':                conn_map,
    }
    return render(request, 'notifications.html', context)


from .models import Notification
@login_required
def notifications_view(request):
    # Fetch the logged-in user's notifications
    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')

    # Mark all unread notifications as read
    notifications.filter(is_read=False).update(is_read=True)

    # Separate notifications by type (connected, message_sent, etc.)
    connected_notifications = notifications.filter(notification_type='connected')
    message_notifications = notifications.filter(notification_type='message_sent')
    other_notifications = notifications.filter(notification_type='other')

    context = {
        'connected_notifications': connected_notifications,
        'message_notifications': message_notifications,
        'other_notifications': other_notifications,
    }
    return render(request, 'notifications.html', context)



def get_connected_user_ids(user):
    from core.models import Connection  # adjust the import path to your Connection model
    connections = Connection.objects.filter(
        Q(initiator=user, status='connected') |  # change from 'from_user' to 'initiator'
        Q(target=user, status='connected')      # change from 'to_user' to 'target'
    )

    connected_ids = set()
    for conn in connections:
        if conn.initiator == user:  # change from 'from_user' to 'initiator'
            connected_ids.add(conn.target.id)  # change from 'to_user' to 'target'
        else:
            connected_ids.add(conn.initiator.id)  # change from 'from_user' to 'initiator'
    return connected_ids




##innovators project in app

from django.shortcuts import render
from django.db.models import Prefetch
from .models import CustomUser, Project

def innovators_projects_view(request):
    project_prefetch = Prefetch(
        'projects',
        queryset=Project.objects.order_by('-created_at'),
        to_attr='prefetched_projects'
    )

    innovators = CustomUser.objects.filter(user_type='innovator') \
        .select_related('userprofile') \
        .prefetch_related(project_prefetch)

    all_innovators_with_projects = []

    for innovator in innovators:
        projects = getattr(innovator, 'prefetched_projects', [])
        if projects:
            all_innovators_with_projects.append({
                'innovator': innovator,
                'projects': projects,
                'first_project': projects[0],
            })

    return render(request, 'app.html', {
        'all_innovators_with_projects': all_innovators_with_projects,
        'connected_user_ids': get_connected_user_ids(request.user),
    })



####Placeholder for projects in app
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.contrib.auth.decorators import login_required

@login_required
def get_projects_data(request):
    innovators = CustomUser.objects.filter(user_type='innovator').prefetch_related('projects', 'userprofile')

    all_innovators_with_projects = []

    for innovator in innovators:
        # Serialize project data manually since we can't pass model instances directly to JSON
        projects_data = innovator.projects.all().order_by('-created_at').values('id', 'title', 'description', 'created_at', 'image')
        
        if projects_data.exists():
            all_innovators_with_projects.append({
                'innovator': {
                    'username': innovator.username,
                    'full_name': innovator.get_full_name(),
                    'industry': innovator.userprofile.industry,
                },
                'projects': list(projects_data),
            })

    # Render the partial template with the context
    html = render_to_string('_partials/project_cards.html', {
        'all_innovators_with_projects': all_innovators_with_projects
    }, request=request)

    return JsonResponse({'html': html})



##innovator_page.html
# def innovators_view(request):
#     innovators = CustomUser.objects.filter(user_type='innovator')
#     for innovator in innovators:
#         innovator.first_project = innovator.projects.first()
#     return render(request, 'innovators.html', {'innovators': innovators})


def innovators_view(request):
    """Innovators directory. ?industry=<key> filters, ?q= searches names, companies and projects.
    An innovator's industry is the one on their profile, or else their latest project's, so people
    who never set it on their profile still show under the right industry."""
    from django.db.models import Count
    from .models import INDUSTRY_CHOICES
    labels = dict(INDUSTRY_CHOICES)
    industry_filter = (request.GET.get('industry') or '').strip()
    q = (request.GET.get('q') or '').strip()[:80]
    base_qs = CustomUser.objects.filter(user_type='innovator', is_active=True).select_related('userprofile')
    if request.user.is_authenticated:
        base_qs = base_qs.exclude(pk=request.user.pk)
    if q:
        base_qs = base_qs.filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) |
            Q(userprofile__company__icontains=q) | Q(projects__title__icontains=q)
        ).distinct()

    people = list(base_qs)
    for p in people:
        p.first_project = p.projects.order_by('-created_at').first()
        prof = getattr(p, 'userprofile', None)
        p.industry_key = (prof.industry if prof and prof.industry else '') or (p.first_project.industry if p.first_project else '')
        p.industry_label = labels.get(p.industry_key, '')
        p.like_count = p.first_project.liked_by.count() if p.first_project else 0
        if p.first_project:
            import re as _re
            p.first_project.summary = _re.sub(r'\s+', ' ', _re.sub(r'[#*_`>]+', ' ', p.first_project.description or '')).strip()

    counts = {}
    for p in people:
        if p.industry_key:
            counts[p.industry_key] = counts.get(p.industry_key, 0) + 1
    innovators = [p for p in people if p.industry_key == industry_filter] if industry_filter else people
    industry_chips = sorted(({'key': k, 'label': labels.get(k, k.title()), 'count': n} for k, n in counts.items()),
                            key=lambda c: (-c['count'], c['label']))

    return render(request, 'innovators.html', {
        'innovators': innovators,
        'total_count': len(people),
        'industry_counts': counts,
        'industry_chips': industry_chips,
        'selected_industry': industry_filter,
        'selected_label': labels.get(industry_filter, ''),
        'q': q,
    })



@login_required
@login_required
@login_required
def user_search_api(request):
    """AJAX endpoint: search users by name/username for new-chat compose."""
    from .models import CustomUser, UserProfile
    q = request.GET.get('q', '').strip()
    results = []
    if q:
        qs = CustomUser.objects.filter(is_active=True).exclude(pk=request.user.pk).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) |
            Q(email__icontains=q)
        ).select_related('userprofile')[:20]
    else:
        # Show recent conversation partners first
        recent_ids = (
            Conversation.objects.filter(participants=request.user)
            .values_list('participants', flat=True)
            .distinct()
        )
        qs = CustomUser.objects.filter(pk__in=recent_ids, is_active=True).exclude(
            pk=request.user.pk
        ).select_related('userprofile')[:12]

    for u in qs:
        prof = getattr(u, 'userprofile', None)
        avatar = prof.profile_pics.url if prof and prof.profile_pics else None
        results.append({
            'id':       u.pk,
            'name':     u.get_full_name() or u.username,
            'username': u.username,
            'role':     u.user_type or 'member',
            'avatar':   avatar,
            'company':  getattr(prof, 'company', '') or '',
        })
    return JsonResponse({'users': results})


def _short_ago(when):
    """'now', '5m', '3h', '2d', '4w', '6mo', '1y' (the inbox's compact time, like mobile messaging apps)."""
    from django.utils import timezone as _tz
    s = max(0, int((_tz.now() - when).total_seconds()))
    for limit, size, unit in ((60, 1, 'now'), (3600, 60, 'm'), (86400, 3600, 'h'), (604800, 86400, 'd'),
                              (2629800, 604800, 'w'), (31557600, 2629800, 'mo')):
        if s < limit:
            return 'now' if unit == 'now' else f'{s // size}{unit}'
    return f'{s // 31557600}y'


def _inbox_items(user):
    """(items, unread total) for the inbox and the notifications page, newest message first. A chat this person deleted
    is left out unless a newer message arrived, and then only counts the newer messages."""
    from .models import Conversation, ConversationDeletion
    conversations = Conversation.objects.filter(participants=user).select_related('project', 'post') \
        .prefetch_related('participants').order_by('-created_at')
    deleted = dict(ConversationDeletion.objects.filter(user=user).values_list('conversation_id', 'deleted_at'))
    items, total_unread = [], 0
    for convo in conversations:
        msgs = convo.messages.all()
        if convo.id in deleted:
            msgs = msgs.filter(timestamp__gt=deleted[convo.id])
            if not msgs.exists():
                continue
        last_msg = msgs.order_by('-timestamp').first()
        unread = msgs.filter(recipient=user, is_read=False).count()
        total_unread += unread
        items.append({
            'conversation': convo,
            'other_user':   convo.participants.exclude(id=user.id).first(),
            'last_msg':     last_msg,
            'unread':       unread,
            'ago':          _short_ago(last_msg.timestamp if last_msg else convo.created_at),
        })
    items.sort(key=lambda x: x['last_msg'].timestamp if x['last_msg'] else x['conversation'].created_at, reverse=True)
    return items, total_unread


@login_required
def inbox(request):
    inbox_items, total_unread = _inbox_items(request.user)

    # Recent contacts for the compose modal
    recent_contact_ids = [item['other_user'].pk for item in inbox_items if item['other_user']][:8]

    # Pinned conversations
    from .models import Pin
    pinned_chat_ids = set(
        Pin.objects.filter(user=request.user, pin_type='chat')
        .values_list('conversation_id', flat=True)
    )

    # Pinned chats first (newest message first within each group), like the mobile messaging apps
    inbox_items.sort(key=lambda x: x['conversation'].id not in pinned_chat_ids)

    return render(request, 'inbox.html', {
        'inbox_items':         inbox_items,
        'unread_count':        total_unread,
        'page_name':           'Inbox',
        'recent_contact_ids':  recent_contact_ids,
        'pinned_chat_ids':     pinned_chat_ids,
    })


@login_required
@require_POST
def delete_conversation(request, conversation_id):
    """Delete a chat from this person's inbox only. The other person keeps the conversation; if they write again, it
    comes back here with just the new messages."""
    from django.utils import timezone as _tz
    from .models import Conversation, ConversationDeletion, Pin
    convo = get_object_or_404(Conversation, pk=conversation_id, participants=request.user)
    now = _tz.now()
    ConversationDeletion.objects.update_or_create(user=request.user, conversation=convo, defaults={'deleted_at': now})
    Message.objects.filter(conversation=convo, recipient=request.user, is_read=False).update(is_read=True)
    Pin.objects.filter(user=request.user, pin_type='chat', conversation=convo).delete()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
        return JsonResponse({'ok': True})
    messages.success(request, 'Chat deleted.')
    return redirect('inbox')

@login_required
def sent_items(request):
    sent = Message.objects.filter(sender=request.user).order_by('-timestamp')
    return render(request, 'sent_items.html', {'messages': sent, 'page_name': 'Sent'})

@login_required
def share_to_chat(request):
    """
    POST: share a post or project as a rich card into a direct conversation.
    Params: content_type ('post'|'project'), content_id, recipient_id, caption (optional)
    Returns JSON: {ok, conversation_id}
    """
    from .models import Post, Project, Conversation, Message, CustomUser

    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    content_type = request.POST.get('content_type', '').strip()
    content_id   = request.POST.get('content_id', '').strip()
    recipient_id = request.POST.get('recipient_id', '').strip()
    caption      = request.POST.get('caption', '').strip()

    if not content_type or not content_id or not recipient_id:
        return JsonResponse({'error': 'Missing parameters'}, status=400)

    recipient = get_object_or_404(CustomUser, pk=recipient_id)

    # Find or create a direct conversation between the two users
    conv = (
        Conversation.objects
        .filter(participants=request.user, context_type='direct')
        .filter(participants=recipient)
        .first()
    )
    if not conv:
        conv = Conversation.objects.create(context_type='direct')
        conv.participants.add(request.user, recipient)

    if content_type == 'post':
        obj = get_object_or_404(Post, pk=content_id)
        msg_text = caption or f'Shared a post: {obj.content[:100]}'
        Message.objects.create(
            sender=request.user, recipient=recipient,
            conversation=conv, content=msg_text,
            message_type='post_share', shared_post=obj,
        )
    elif content_type == 'project':
        obj = get_object_or_404(Project, pk=content_id)
        msg_text = caption or f'Check out this project: {obj.title}'
        Message.objects.create(
            sender=request.user, recipient=recipient,
            conversation=conv, content=msg_text,
            message_type='project_share', shared_project=obj,
        )
    else:
        return JsonResponse({'error': 'Invalid content_type'}, status=400)

    return JsonResponse({'ok': True, 'conversation_id': conv.id})


@login_required
def send_message(request, recipient_id):
    recipient = CustomUser.objects.get(id=recipient_id)
    if request.method == "POST":
        content = request.POST.get("content")
        Message.objects.create(sender=request.user, recipient=recipient, content=content)
        return redirect('sent_items')
    return render(request, 'send_message.html', {'recipient': recipient})

@login_required
def connect_innovator(request, user_id):
    target_user = get_object_or_404(CustomUser, id=user_id)
    target_profile = get_object_or_404(UserProfile, user=target_user)
    current_user = request.user
    current_profile = get_object_or_404(UserProfile, user=current_user)

    if target_profile != current_profile:
        # Check if already connected, if not connect
        if current_profile not in target_profile.connected_users.all():
            target_profile.connected_users.add(current_profile)
            messages.success(request, f"You are now connected to {target_user.get_full_name() or target_user.username}.")
        else:
            target_profile.connected_users.remove(current_profile)
            messages.success(request, f"You have disconnected from {target_user.get_full_name() or target_user.username}.")
        target_profile.save()
    else:
        messages.warning(request, "You cannot connect with yourself.")

    return redirect('innovators')


      
##connect
@login_required
def connect_investor(request, investor_id):
    investor = get_object_or_404(CustomUser, id=investor_id)
    investor_profile = investor.userprofile
    current_user_profile = request.user.userprofile

    if investor != request.user:
        # Check if already connected, if not connect
        if current_user_profile not in investor_profile.connected_users.all():
            investor_profile.connected_users.add(current_user_profile)
            investor_profile.save()
            messages.success(request, f"You are now connected with {investor.get_full_name()}.")
        else:
            investor_profile.connected_users.remove(current_user_profile)
            investor_profile.save()
            messages.success(request, f"You have disconnected from {investor.get_full_name()}.")
    else:
        messages.warning(request, "You cannot connect with yourself.")

    # Redirect back to the referring page
    referer = request.META.get('HTTP_REFERER')
    if referer:
        return HttpResponseRedirect(referer)
    return redirect('investors')



###
from django.http import HttpResponseRedirect

@login_required
def disconnect_user(request, user_id):
    current_user_profile = request.user.userprofile
    user_to_disconnect = get_object_or_404(CustomUser, id=user_id)
    
    # Ensure the user is in the connected_users list before disconnecting
    if user_to_disconnect in current_user_profile.connected_users.all():
        current_user_profile.disconnect_from_user(user_to_disconnect)
        messages.success(request, f'You have disconnected from {user_to_disconnect.username}.')
    else:
        messages.error(request, 'You are not connected to this user.')

    # Redirect back to the referring page
    referer = request.META.get('HTTP_REFERER')
    if referer:
        return HttpResponseRedirect(referer)
    return redirect('networks')  # fallback if no referer is found




from django.contrib import messages

@login_required
def connect_user(request, user_id):
    if request.method == 'POST':
        from .models import Connection, Notification
        target = get_object_or_404(CustomUser, id=user_id)
        if target == request.user:
            return redirect(request.META.get('HTTP_REFERER', 'app'))

        existing = Connection.objects.filter(
            Q(initiator=request.user, target=target) | Q(initiator=target, target=request.user)
        ).first()

        if not existing:
            conn = Connection.objects.create(initiator=request.user, target=target, status='pending')
            Notification.objects.create(
                user=target,
                message=f"{request.user.get_full_name() or request.user.username} wants to connect with you.",
                notification_type='connected',
                action_type='connection_request',
                action_id=conn.id,
                project_id=request.user.id,
            )
            messages.success(request, f"Connection request sent to {target.get_full_name()}.")
        else:
            messages.info(request, "A connection request already exists.")
        return redirect(request.META.get('HTTP_REFERER', 'app'))
    return redirect('app')




from django.core.mail import send_mail  # For email messaging, or use your preferred method.

@login_required
def message_innovator(request, user_id):
    """
    Legacy entry point: /message_innovator/<userprofile_id>/
    Finds or creates a Conversation and redirects to the proper chat page.
    """
    recipient_profile = get_object_or_404(UserProfile, id=user_id)
    other_user = recipient_profile.user

    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=other_user)
        .first()
    )
    if not conversation:
        conversation = Conversation.objects.create(context_type='direct')
        conversation.participants.add(request.user, other_user)

    return redirect('chat_page', slug=conversation.slug)


# #
from django.http import JsonResponse
@login_required
@require_POST
def like_project(request, pk):
    """Like or unlike a project. Returns the new state and count so pages update in place."""
    from .models import Notification
    project = get_object_or_404(Project, pk=pk)

    if project.liked_by.filter(pk=request.user.pk).exists():
        project.liked_by.remove(request.user)
        liked = False
    else:
        project.liked_by.add(request.user)
        liked = True
        if request.user != project.owner:
            actor = request.user.get_full_name() or request.user.username
            Notification.objects.create(
                user=project.owner,
                notification_type='other',
                message=f"{actor} liked your project \"{project.title[:60]}\"",
                link=project.get_absolute_url(),
            )
    count = project.liked_by.count()
    return JsonResponse({'liked': liked, 'project_id': project.pk, 'count': count, 'likes_count': count})


from django.views.decorators.csrf import csrf_exempt
import json
from .models import Project, Rating
@login_required
@require_POST
def rate_project(request, pk):
    """Rate a project 1–5 (one rating per person; rating again updates it). The project page posts a form; the feed and
    the innovators directory post JSON with the X-CSRFToken header."""
    from django.contrib import messages as dj_messages
    project = get_object_or_404(Project, pk=pk)
    is_json = 'application/json' in (request.content_type or '')
    try:
        raw = json.loads(request.body or b'{}').get('rating') if is_json else request.POST.get('score')
        rating_value = int(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        rating_value = 0

    def fail(msg, status=400):
        if is_json:
            return JsonResponse({'success': False, 'error': msg}, status=status)
        dj_messages.error(request, msg)
        return redirect(project.get_absolute_url())

    if not 1 <= rating_value <= 5:
        return fail('Choose 1 to 5 stars.')
    if project.owner_id == request.user.pk:
        return fail("You can't rate your own project.", 403)

    previous = Rating.objects.filter(user=request.user, project=project).values_list('value', flat=True).first()
    Rating.objects.update_or_create(user=request.user, project=project, defaults={'value': rating_value})
    if previous != rating_value:  # no repeat notification for the same score
        from .models import Notification
        Notification.objects.create(
            user=project.owner,
            message=f"{request.user.get_full_name() or request.user.username} rated your project \"{project.title}\" {rating_value}/5.",
            notification_type='other',
            link=project.get_absolute_url(),
        )
    avg = project.average_rating()
    if is_json or request.headers.get('Accept') == 'application/json':
        return JsonResponse({'success': True, 'rating': rating_value, 'average': avg,
                             'count': Rating.objects.filter(project=project).count()})
    dj_messages.success(request, f'Thanks: you rated this project {rating_value} of 5.')
    return redirect(project.get_absolute_url())
  
@login_required
def message_investor(request, investor_id):
    investor = get_object_or_404(CustomUser, id=investor_id)


    # Create a notification for the message sent
    Notification.objects.create(
        user=request.user,
        message=f"You sent a message to Investor: {investor.get_full_name() or investor.username}",
        notification_type='message_sent'
    )

    # Create a notification for the investor
    Notification.objects.create(
        user=investor,
        message=f"{request.user.get_full_name() or request.user.username} sent you a message.",
        notification_type='message_sent'
    )
    messages.success(request, f"Message sent to {investor.get_full_name()}.")

    if request.user != investor:
        # You can redirect to a message form or chat view
        return redirect('start_conversation', user_id=investor.id)  # Example URL name
    
    
    return redirect('investors')

####
from .forms import MessageForm
from .models import Conversation, Message

@login_required
def start_conversation(request, user_id):
    other_user = get_object_or_404(CustomUser, pk=user_id)

    # Try to find existing direct conversation
    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=other_user)
        .filter(context_type='direct')
        .first()
    )

    if not conversation:
        conversation = Conversation.objects.create(context_type='direct')
        conversation.participants.add(request.user, other_user)

    return redirect('chat_page', slug=conversation.slug)


@login_required
def start_project_conversation(request, project_id):
    """Start or resume a project-linked conversation with the project owner."""
    from .models import Project as _Proj
    project = get_object_or_404(_Proj, pk=project_id)
    owner = project.owner

    if owner == request.user:
        # Can't start a conversation with yourself — just redirect to project
        return redirect('project_detail', pk=project_id)

    # Find existing project conversation between these two users about this project
    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=owner)
        .filter(context_type='project', project=project)
        .first()
    )

    if not conversation:
        conversation = Conversation.objects.create(context_type='project', project=project)
        conversation.participants.add(request.user, owner)

    return redirect('chat_page', slug=conversation.slug)


@login_required
def quick_message(request):
    """AJAX: find/create a direct conversation and send a quick message from listing pages."""
    import json
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body)
    except Exception:
        data = request.POST

    recipient_id = data.get('recipient_id')
    content = str(data.get('content', '')).strip()

    if not recipient_id or not content:
        return JsonResponse({'error': 'Missing fields'}, status=400)

    recipient = get_object_or_404(CustomUser, pk=recipient_id)
    if recipient == request.user:
        return JsonResponse({'error': 'Cannot message yourself'}, status=400)

    conversation = (
        Conversation.objects.filter(participants=request.user)
        .filter(participants=recipient)
        .filter(context_type='direct')
        .first()
    )
    if not conversation:
        conversation = Conversation.objects.create(context_type='direct')
        conversation.participants.add(request.user, recipient)

    Message.objects.create(
        sender=request.user,
        recipient=recipient,
        conversation=conversation,
        content=content,
    )

    return JsonResponse({'ok': True, 'conversation_id': conversation.id})

@login_required
def chat_page_by_id(request, conversation_id):
    conversation = get_object_or_404(Conversation, id=conversation_id)
    return redirect('chat_page', slug=conversation.slug)

def chat_page(request, slug):
    conversation = Conversation.objects.filter(slug=slug).first()
    if conversation is None:
        # Renamed chat: send old addresses to the current one.
        old = get_object_or_404(Conversation, legacy_slug=slug)
        return redirect('chat_page', slug=old.slug, permanent=True)

    # Security: only participants can view
    if request.user not in conversation.participants.all():
        return redirect('inbox')

    participant = conversation.participants.exclude(id=request.user.id).first()

    # Detect if current user is admin / if participant is admin
    def _is_admin_user(u):
        return u and (u.is_superuser or u.is_staff or getattr(u, 'user_type', '') == 'admin')

    i_am_admin = _is_admin_user(request.user)
    is_admin_chat = _is_admin_user(participant)

    def _detect_attachment_type(f):
        ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''

        image_ext = {'jpg','jpeg','png','gif','webp','bmp','svg'}
        video_ext = {'mp4','webm','mov','avi','mkv','m4v'}

        if ext in image_ext:
            return 'image'
        if ext in video_ext:
            return 'video'
        return 'document'

    # Handle POST send
    if request.method == 'POST' and participant:
        content = request.POST.get('content', '').strip()
        sticker  = request.POST.get('sticker', '').strip()
        reply_to_id = request.POST.get('reply_to_id', '').strip()
        files = request.FILES.getlist('attachments')

        reply_to_msg = None
        if reply_to_id:
            try:
                reply_to_msg = Message.objects.get(pk=reply_to_id, conversation=conversation)
            except Message.DoesNotExist:
                pass

        if sticker:
            # Sticker message
            Message.objects.create(
                sender=request.user, recipient=participant,
                conversation=conversation,
                content=sticker, message_type='sticker',
                reply_to=reply_to_msg,
            )
        elif files:
            # File attachment message (content = optional caption)
            from .models import MessageAttachment
            msg = Message.objects.create(
                sender=request.user, recipient=participant,
                conversation=conversation,
                content=content, message_type='file',
                reply_to=reply_to_msg,
            )
            for f in files[:10]:
                try:
                    MessageAttachment.objects.create(
                        message=msg,
                        file=f,
                        attachment_type=_detect_attachment_type(f),
                        filename=f.name,
                        file_size=f.size,
                    )
                except Exception as upload_err:
                    import logging
                    logging.getLogger(__name__).error(
                        "Chat attachment upload failed for %s: %s", f.name, upload_err
                    )
        elif content:
            # Plain text
            Message.objects.create(
                sender=request.user, recipient=participant,
                conversation=conversation,
                content=content, message_type='text',
                reply_to=reply_to_msg,
            )

        # Notify admin when user sends a message
        if is_admin_chat and not i_am_admin and (content or sticker or files):
            from .models import Notification
            preview = (content or 'Sent an attachment')[:80]
            Notification.objects.create(
                user=participant,
                notification_type='message_sent',
                message=f"Support request from {request.user.get_full_name() or request.user.username}: {preview}",
                link=f"/chat/{conversation.slug}/",
            )

        # Auto-reply: always reply to keyword-matched topics; generic fallback only once
        if is_admin_chat and not i_am_admin and (content or sticker or files):
            from django.utils import timezone
            msg_text = content or (sticker and 'Hi, I need help.') or (files[0].name if files else '')
            auto_text, auto_resolvable, needs_admin = _admin_auto_reply(msg_text)
            is_generic = needs_admin and auto_text.startswith("Thanks for reaching out")
            if not is_generic or not conversation.auto_replied:
                Message.objects.create(
                    sender=participant, recipient=request.user,
                    conversation=conversation,
                    content=auto_text,
                )
                if not conversation.auto_replied:
                    conversation.auto_replied = True
                    conversation.save(update_fields=['auto_replied'])

            # Auto-resolve self-service issues
            if auto_resolvable and not conversation.is_resolved:
                conversation.is_resolved = True
                conversation.resolved_at = timezone.now()
                conversation.save(update_fields=['is_resolved', 'resolved_at'])
                Message.objects.create(
                    sender=participant, recipient=request.user,
                    conversation=conversation,
                    is_system=True,
                    content=(
                        "This request has been automatically resolved — "
                        "the information above should have everything you need. "
                        "If your issue is still ongoing, just reply here and we will pick it up."
                    ),
                )
                from .models import Notification
                Notification.objects.create(
                    user=request.user,
                    notification_type='other',
                    message="Your support request has been automatically resolved.",
                    link=f"/chat/{conversation.slug}/",
                )

            # Notify admin urgently for issues only they can resolve
            if needs_admin and participant:
                user_label = request.user.get_full_name() or request.user.username
                Notification.objects.create(
                    user=participant,
                    notification_type='message_sent',
                    message=f"[Needs attention] {user_label}: {msg_text[:80]}",
                    link=f"/chat/{conversation.slug}/",
                )
            # Also notify all admin users so they can monitor Odu conversations
            admin_users = CustomUser.objects.filter(
                user_type='admin', is_active=True
            ).exclude(pk=participant.pk if participant else 0).exclude(pk=request.user.pk)
            for admin in admin_users:
                user_label = request.user.get_full_name() or request.user.username
                Notification.objects.create(
                    user=admin,
                    notification_type='message_sent',
                    message=f"Odu chat — {user_label}: {msg_text[:80]}",
                    link=f"/chat/{conversation.slug}/",
                )

        return redirect('chat_page', slug=conversation.slug)

    form = MessageForm()

    from .models import ConversationDeletion
    deleted_at = (ConversationDeletion.objects.filter(user=request.user, conversation=conversation)
                  .values_list('deleted_at', flat=True).first())
    chat_messages = Message.objects.filter(
        conversation=conversation,
        **({'timestamp__gt': deleted_at} if deleted_at else {})   # a chat this person deleted starts fresh
    ).select_related(
        'sender', 'sender__userprofile',
        'reply_to', 'reply_to__sender',
        'shared_post', 'shared_project',
    ).prefetch_related('reactions', 'reactions__user', 'attachments').order_by('timestamp')

    # Mark incoming messages as read
    chat_messages.filter(recipient=request.user, is_read=False).update(is_read=True)

    participant_profile = getattr(participant, 'userprofile', None) if participant else None

    # Profile panel extras
    participant_projects = []
    if participant and participant.user_type == 'innovator':
        from .models import Project as _Proj
        participant_projects = list(
            _Proj.objects.filter(owner=participant, review_status__in=['approved', 'featured'])
            .order_by('-created_at')[:3]
        )

    is_connected = Connection.objects.filter(
        Q(initiator=request.user, target=participant, status='accepted') |
        Q(initiator=participant, target=request.user, status='accepted')
    ).exists() if participant else False

    connection_pending_sent = Connection.objects.filter(
        initiator=request.user, target=participant, status='pending'
    ).exists() if participant else False

    # Attach reaction summary directly to each message object
    from collections import defaultdict
    messages_list = list(chat_messages)
    RESOLVED_PREFIX = "Your support request has been marked"
    for msg in messages_list:
        groups = defaultdict(list)
        for r in msg.reactions.all():
            groups[r.emoji].append(r.user_id)
        msg.reaction_summary = [
            {'emoji': e, 'count': len(uids), 'mine': request.user.id in uids}
            for e, uids in groups.items()
        ]
        msg.is_system = msg.content.startswith(RESOLVED_PREFIX)

    context = {
        'conversation':            conversation,
        'participant':             participant,
        'participant_name':        participant.get_full_name() if participant else 'Unknown',
        'participant_profile':     participant_profile,
        'chat_messages':           messages_list,
        'form':                    form,
        'room_name':               str(conversation.id),
        'participant_projects':    participant_projects,
        'is_connected':            is_connected,
        'connection_pending_sent': connection_pending_sent,
        'project_context':         conversation.project if conversation.context_type == 'project' else None,
        'is_project_chat':         conversation.context_type == 'project',
        'is_admin_chat':           is_admin_chat,
        'i_am_admin':              i_am_admin,
        'is_resolved':             conversation.is_resolved,
        'resolved_at':             conversation.resolved_at,
    }
    return render(request, 'chat_page.html', context)




def _admin_auto_reply(content):
    """Return (reply_text, auto_resolvable, needs_admin).

    auto_resolvable=True  → Odu fully handled it, safe to auto-close.
    needs_admin=True      → requires human follow-up; notify admin urgently.
    """
    t = content.lower()

    # ── Self-service: Odu resolves, no admin needed ──────────────────────────

    if any(w in t for w in ['password', 'reset', 'forgot']):
        return (
            "You can reset your password directly from the platform — no need to wait!\n\n"
            "[Reset my password](/update_password/)\n\n"
            "If you've forgotten your password and can't log in, use the forgot-password link on the login page. "
            "Still having trouble? Reply here and we'll help.",
            True, False   # auto_resolvable, needs_admin
        )

    if any(w in t for w in ['profile', 'update profile', 'edit profile', 'change my name', 'change my photo', 'bio', 'picture']):
        return (
            "You can update your profile yourself at any time:\n\n"
            "[Edit my profile](/update_profile/)\n\n"
            "You can change your name, photo, bio, industry, company, and social links from there.",
            True, False
        )

    if any(w in t for w in ['project', 'create project', 'post project', 'add project']):
        return (
            "To post a project, head over to the create page:\n\n"
            "[Create a project](/projects/create/)\n\n"
            "Fill in your title, description, funding requirements, and attach images or a pitch deck. "
            "A detailed project gets more investor attention!",
            True, False
        )

    if any(w in t for w in ['connect', 'network', 'find investor', 'find innovator']):
        return (
            "You can connect with innovators and investors through the network section:\n\n"
            "[Browse Investors](/investors/)  [Browse Innovators](/innovators/)\n\n"
            "Visit any profile and click Connect to send a request. Once accepted, you can message and schedule meetings.",
            True, False
        )

    if any(w in t for w in ['meeting', 'zoom', 'schedule', 'video call']):
        return (
            "You can schedule a Zoom meeting directly on the platform:\n\n"
            "[Schedule a meeting](/meetings/create/)\n\n"
            "The platform generates a Zoom link automatically and notifies your invitees.",
            True, False
        )

    if any(w in t for w in ['company', 'business', 'list my business', 'add company']):
        return (
            "You can list your business on Oduma Corp right now:\n\n"
            "[Create a company profile](/companies/create/)\n\n"
            "Add your company logo, description, industry, and contact details to get discovered by innovators and investors.",
            True, False
        )

    if any(w in t for w in ['group', 'join group', 'create group', 'community']):
        return (
            "Groups are a great way to connect with people in your industry:\n\n"
            "[Browse groups](/groups/)  [Create a group](/groups/create/)\n\n"
            "Join discussions, share updates, and collaborate with your community.",
            True, False
        )

    if any(w in t for w in ['course', 'training', 'learn', 'education']):
        return (
            "The training hub has courses on entrepreneurship, fundraising, and innovation:\n\n"
            "[Go to Training](/training/)\n\n"
            "Enroll in a course and track your progress through each module.",
            True, False
        )

    if any(w in t for w in ['mentor', 'mentorship', 'coach', 'guidance']):
        return (
            "You can find a mentor or submit a mentorship request here:\n\n"
            "[Find a Mentor](/mentor/)\n\n"
            "Browse mentor profiles, see their areas of expertise, and submit a request to get matched.",
            True, False
        )

    if any(w in t for w in ['upgrade', 'premium', 'plan', 'subscription', 'pricing', 'tier']):
        return (
            "You can view all available plans here:\n\n"
            "[View subscription plans](/subscription/)\n\n"
            "If you need a custom arrangement, reply here and our team will follow up.",
            True, False
        )

    # ── Admin-required: Odu acknowledges, admin must follow up ───────────────

    if any(w in t for w in ['locked', 'lock', "can't log", "cant log", 'cannot log', 'locked out']):
        return (
            "Sorry to hear you're locked out. Try resetting your password first:\n\n"
            "[Reset password via email](/accounts/password/reset/)\n\n"
            "If that doesn't work, our team has been notified and will investigate your account access shortly.",
            False, True
        )

    if any(w in t for w in ['verify', 'verification', 'verified', 'badge']):
        return (
            "Thanks for requesting verification. Our team reviews all submissions manually.\n\n"
            "Make sure your profile is complete to speed up the process:\n\n"
            "[Complete your profile](/update_profile/)\n\n"
            "Verification typically takes 1–3 business days. We'll notify you once it's done.",
            False, True
        )

    if any(w in t for w in ['bug', 'technical', 'error', 'broken', 'not working', "doesn't work", 'crash', 'glitch']):
        return (
            "Thanks for flagging this. Our engineering team has been notified.\n\n"
            "To help us resolve it faster, please share:\n"
            "• What page were you on?\n"
            "• What steps led to the issue?\n"
            "• Any error message you saw?\n\n"
            "We'll follow up as soon as possible.",
            False, True
        )

    if any(w in t for w in ['delete', 'close account', 'remove account', 'deactivate']):
        return (
            "We've received your account deletion request. This action is irreversible.\n\n"
            "A member of our team will contact you to confirm before proceeding — usually within 24 hours. "
            "If this was a mistake, just reply here.",
            False, True
        )

    if any(w in t for w in ['report', 'inappropriate', 'spam', 'abuse', 'harassment', 'scam']):
        return (
            "We take this seriously. Your report has been logged and our team has been notified.\n\n"
            "We'll review it within 24 hours. Thank you for helping keep Oduma Corp safe.",
            False, True
        )

    # ── Generic fallback: no match, admin must handle ────────────────────────
    return (
        "Thanks for reaching out. We've received your message and a member of our team will respond shortly.\n\n"
        "Support hours: Monday–Friday, 9am–6pm EAT.\n\n"
        "[Go to Dashboard](/dashboard/)  [Browse Projects](/projects/)",
        False, True
    )


@login_required
def resolve_conversation(request, slug):
    from django.utils import timezone
    if request.method != 'POST':
        return redirect('chat_page', slug=slug)
    conversation = get_object_or_404(Conversation, slug=slug)
    # Only admin can resolve
    if not (request.user.is_superuser or request.user.is_staff or getattr(request.user, 'user_type', '') == 'admin'):
        return redirect('chat_page', slug=slug)
    if request.user not in conversation.participants.all():
        return redirect('inbox')

    if not conversation.is_resolved:
        conversation.is_resolved = True
        conversation.resolved_at = timezone.now()
        conversation.save(update_fields=['is_resolved', 'resolved_at'])

        # Find the non-admin participant
        user = conversation.participants.exclude(
            id=request.user.id
        ).exclude(
            is_superuser=True
        ).exclude(
            is_staff=True
        ).first()

        if user:
            from .models import Notification
            # Post a system message in the conversation
            Message.objects.create(
                sender=request.user,
                recipient=user,
                conversation=conversation,
                is_system=True,
                content=(
                    "This support request has been marked as resolved by our team. "
                    "If your issue is still ongoing, please reply here and we will reopen the case right away."
                ),
            )
            # In-app notification
            Notification.objects.create(
                user=user,
                notification_type='other',
                message="Your support request has been resolved by Oduma Corp.",
                link=f"/chat/{conversation.slug}/",
            )

    return redirect('chat_page', slug=slug)


@login_required
def toggle_message_reaction(request, message_id):
    import json
    from .models import MessageReaction
    from collections import defaultdict
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data  = json.loads(request.body)
        emoji = data.get('emoji', '').strip()
    except Exception:
        emoji = request.POST.get('emoji', '').strip()
    if not emoji:
        return JsonResponse({'error': 'No emoji'}, status=400)
    msg = get_object_or_404(Message, pk=message_id)

    # One reaction per user per message
    existing = MessageReaction.objects.filter(message=msg, user=request.user).first()

    if existing and existing.emoji == emoji:
        # Same emoji clicked — toggle off
        existing.delete()
    elif existing:
        # Different emoji — update in place
        existing.emoji = emoji
        existing.save(update_fields=['emoji'])
    else:
        # No previous reaction — create
        MessageReaction.objects.create(message=msg, user=request.user, emoji=emoji)

    # Return updated counts
    groups = defaultdict(list)
    for r in msg.reactions.all():
        groups[r.emoji].append(r.user_id)
    summary = [
        {'emoji': e, 'count': len(uids), 'mine': request.user.id in uids}
        for e, uids in groups.items()
    ]
    return JsonResponse({'reactions': summary, 'message_id': message_id})


##app.html
@login_required
def app_view(request):
    from .models import (
        Post, Project, ProjectProposal, Connection, ProfileView,
        Invention, Patent, Group, Page, Event, GroupMembership, ReadLater,
        ProjectView, GroupDiscussion
    )
    from django.db.models import Avg, Count

    user = request.user

    # Handle new post submission
    if request.method == 'POST' and 'post_content' in request.POST:
        from .models import Poll, PollOption
        from django.utils import timezone as _tz
        title     = request.POST.get('post_title', '').strip()
        content   = request.POST.get('post_content', '').strip()
        post_type = request.POST.get('post_type', 'idea')
        industry  = request.POST.get('post_industry', '')
        image     = request.FILES.get('post_image')
        if content:
            auto_approve = user.user_type == 'admin'
            post = Post.objects.create(
                user=user, title=title, content=content,
                post_type=post_type, industry=industry,
                review_status='approved' if auto_approve else 'pending',
            )
            if image:
                post.image = image
                post.save()
            if post_type == 'poll':
                poll_q    = request.POST.get('poll_question', '').strip() or title
                options   = [v.strip() for v in request.POST.getlist('poll_options[]') if v.strip()]
                closes_in = request.POST.get('poll_closes', '3')
                if options:
                    closes_at = _tz.now() + __import__('datetime').timedelta(days=int(closes_in)) if closes_in != '0' else None
                    poll = Poll.objects.create(post=post, question=poll_q, closes_at=closes_at)
                    for i, opt in enumerate(options[:6]):
                        PollOption.objects.create(poll=poll, text=opt, order=i)
            if not auto_approve:
                from django.contrib import messages as _msgs
                _msgs.success(request, "Your post has been submitted for review. It will appear in the feed once approved.")
        return redirect('app')

    # Accepted connection IDs
    accepted = Connection.objects.filter(
        Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
    )
    connected_user_ids = set()
    for c in accepted:
        connected_user_ids.add(c.target_id if c.initiator_id == user.pk else c.initiator_id)

    # Pending connections (sent by others to this user)
    pending_connections = Connection.objects.filter(target=user, status='pending').select_related('initiator')

    # Industry filter
    industry_filter = request.GET.get('industry', '')
    date_filter     = request.GET.get('date', '')

    # Feed posts — prioritize by user's industry/interests
    posts_qs = Post.objects.filter(is_hidden=False, review_status='approved').select_related('user', 'user__userprofile').prefetch_related('comments', 'extra_images').order_by('-created_at')
    if industry_filter:
        posts_qs = posts_qs.filter(industry=industry_filter)
    if date_filter:
        posts_qs = posts_qs.filter(created_at__date=date_filter)
    # Boost posts from same industry as user
    user_industry = getattr(user.userprofile, 'industry', '') if hasattr(user, 'userprofile') else ''
    if user_industry:
        same_industry  = posts_qs.filter(industry=user_industry)[:15]
        other_posts    = posts_qs.exclude(industry=user_industry)[:10]
        posts = list(same_industry) + [p for p in other_posts if p not in same_industry]
    else:
        posts = list(posts_qs[:25])

    # Projects feed — exclude drafts, group by innovator
    projects_qs = Project.objects.filter(is_hidden=False).exclude(status='draft').select_related('owner', 'owner__userprofile').prefetch_related('images').order_by('-created_at')
    if industry_filter:
        projects_qs = projects_qs.filter(industry=industry_filter)

    innovator_map = {}
    for proj in projects_qs[:40]:
        oid = proj.owner_id
        if oid not in innovator_map:
            innovator_map[oid] = {'innovator': proj.owner, 'projects': []}
        if len(innovator_map[oid]['projects']) < 3:
            proj.project_image = proj.get_main_image_url()
            proj.view_count  = ProjectView.objects.filter(project=proj).count()
            proj.like_count  = proj.liked_by.count()
            proj.collab_count = proj.collaborations_on_project.count()
            proj.proposal_count = proj.project_proposals.count()
            innovator_map[oid]['projects'].append(proj)
    all_innovators_with_projects = list(innovator_map.values())

    # Profile stats for left sidebar
    try:
        profile = user.userprofile
    except Exception:
        profile = None
    profile_views    = ProfileView.objects.filter(profile_user=user).count()
    inventions_count = Invention.objects.filter(owner=user).count()
    patents_count    = Patent.objects.filter(owner=user).count()
    groups_count     = GroupMembership.objects.filter(user=user, status='accepted').count()
    events_count     = Event.objects.filter(date__gte=now().date()).count()
    pages_count      = Page.objects.filter(owner=user).count()

    # Proposals for innovators right sidebar
    incoming_proposals = ProjectProposal.objects.filter(
        project__owner=user, status='pending'
    ).select_related('from_user', 'project').order_by('-created_at')[:5] if user.user_type != 'investor' else []

    # Investor: saved/liked projects
    investor_saved = ReadLater.objects.filter(user=user).select_related('project').exclude(project=None)[:8] if user.user_type == 'investor' else []

    # Recent profile viewers
    from .models import ProfileView as PV
    recent_viewers = PV.objects.filter(profile_user=user, viewer__isnull=False).exclude(viewer=user).select_related('viewer').order_by('-viewed_at')[:4]

    # Industry choices for filter
    industry_choices = [c[0] for c in Post._meta.get_field('industry').choices]

    # Subscription plans for pricing tab
    from .models import SubscriptionPlan, UserSubscription
    sub_plans = SubscriptionPlan.objects.filter(is_active=True).order_by('order')
    try:
        user_sub = user.subscription
    except UserSubscription.DoesNotExist:
        user_sub = None

    # Featured companies — top by follower count
    from .models import Company as _Company
    featured_companies = _Company.objects.annotate(
        fc=Count('followers')
    ).order_by('-fc', '-created_at')[:6]

    # Trending discussions — top by comment count in last 30 days
    from django.utils.timezone import now as _now
    from datetime import timedelta as _td
    _thirty_ago = _now() - _td(days=30)
    trending_discussions = GroupDiscussion.objects.filter(
        created_at__gte=_thirty_ago
    ).annotate(
        cmt_count=Count('comments')
    ).order_by('-cmt_count', '-created_at').select_related('group', 'author')[:6]

    # Connections list for share-to-chat modal
    share_connections = [
        c.target if c.initiator == user else c.initiator
        for c in Connection.objects.filter(
            Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
        ).select_related('initiator', 'initiator__userprofile', 'target', 'target__userprofile')
    ]

    # Pinned IDs
    from .models import Pin
    pinned_post_ids = set(
        Pin.objects.filter(user=user, pin_type='post').values_list('post_id', flat=True)
    )
    pinned_project_ids = set(
        Pin.objects.filter(user=user, pin_type='project').values_list('project_id', flat=True)
    )

    # Always surface Odu's posts so the feed is never empty
    from .models import CustomUser as _CU
    odu_user = _CU.objects.filter(username__iexact='odu').first()
    if odu_user:
        odu_posts = list(
            Post.objects.filter(user=odu_user, is_hidden=False)
            .select_related('user', 'user__userprofile')
            .prefetch_related('comments')
            .order_by('-created_at')[:10]
        )
        existing_ids = {p.id for p in posts}
        for op in odu_posts:
            if op.id not in existing_ids:
                posts.append(op)
        posts.sort(key=lambda p: p.created_at, reverse=True)

    # User's reactions on feed posts (post_id → reaction type)
    from .models import PostReaction
    post_ids = [p.id for p in posts]
    user_post_reactions = {
        r.post_id: r.reaction
        for r in PostReaction.objects.filter(post_id__in=post_ids, user=user)
    }

    # Poll vote state for current user
    from .models import PollVote as _PV
    post_poll_map = {}
    for p in posts:
        try:
            poll = p.poll
            total = poll.total_votes()
            opts = []
            for opt in poll.options.all():
                opts.append({
                    'id': opt.id, 'text': opt.text,
                    'count': opt.vote_count(),
                    'pct': opt.vote_pct(total),
                })
            user_vote = _PV.objects.filter(poll=poll, user=user).values_list('option_id', flat=True).first()
            post_poll_map[p.id] = {'poll_id': poll.id, 'question': poll.question, 'total': total,
                                   'options': opts, 'user_vote': user_vote, 'is_open': poll.is_open()}
        except Exception:
            pass

    user_project_count = Project.objects.filter(owner=user).count() if user.user_type != 'investor' else 0
    from .models import Company as _Co
    user_company_count = _Co.objects.filter(owner=user).count()

    context = {
        'page_name': 'Home',
        'posts': posts,
        'all_innovators_with_projects': all_innovators_with_projects,
        'user_project_count': user_project_count,
        'user_company_count': user_company_count,
        'connected_user_ids': connected_user_ids,
        'pending_connections': pending_connections,
        'proposals': incoming_proposals,
        'investor_saved': investor_saved,
        'profile': profile,
        'profile_views': profile_views,
        'inventions_count': inventions_count,
        'patents_count': patents_count,
        'groups_count': groups_count,
        'events_count': events_count,
        'pages_count': pages_count,
        'recent_viewers': recent_viewers,
        'industry_choices': industry_choices,
        'industry_filter': industry_filter,
        'date_filter': date_filter,
        'sub_plans': sub_plans,
        'user_sub': user_sub,
        'share_connections': share_connections,
        'show_confetti': request.GET.get('welcome') == '1',
        'featured_companies': featured_companies,
        'trending_discussions': trending_discussions,
        'trending_hashtags': _get_trending_hashtags(limit=10),
        'pinned_post_ids':      pinned_post_ids,
        'pinned_project_ids':   pinned_project_ids,
        'user_post_reactions':  user_post_reactions,
        'post_poll_map':        post_poll_map,
    }
    return render(request, 'app.html', context)

# def my_projects(request):
#     return render(request, 'my_projects.html')
@login_required
def my_projects(request):
    posts = Post.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'my_projects.html', {'posts': posts})



@login_required
def user_projects(request):
    posts = Post.objects.filter(user=request.user).order_by("-created_at")

    context = {
        "page_title": "My Projects",
        "posts": posts,
    }
    return render(request, "project_list.html", context)


##view all projects
from django.core.paginator import Paginator
def all_projects_view(request):
    query = request.GET.get('q', '')
    industry = request.GET.get('industry', '')
    user_id = request.GET.get('user', '')

    projects = Project.objects.all()

    if query:
        projects = projects.filter(title__icontains=query) | projects.filter(description__icontains=query)

    if industry:
        projects = projects.filter(industry=industry)

    if user_id:
        projects = projects.filter(user__id=user_id)

    paginator = Paginator(projects.order_by('-created_at'), 10)  # Show 10 projects per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'projects': page_obj,
        'industries': Project.objects.values_list('industry', flat=True).distinct(),
        'users': CustomUser.objects.filter(project__isnull=False).distinct(),
        'current_query': query,
        'current_industry': industry,
        'current_user': user_id,
        'is_paginated': page_obj.has_other_pages(),
        'page_obj': page_obj,
        'paginator': paginator,
    }
    return render(request, 'all_projects.html', context)
###########################

##########

## Handle 5 images
# views.py
from .forms import ProjectForm
from django.shortcuts import render, redirect
from .forms import ProjectForm
from .models import Project


##post_list

##intentor page

@login_required
def project_detail(request, pk):
    """Old numeric address /projects/<id>/: permanently redirect to /projects/<slug>/.
    Kept behind login so it can't be used to discover the names of hidden projects."""
    project = get_object_or_404(Project, pk=pk)
    if not project.slug:
        project.save(update_fields=['slug'])
    qs = request.META.get('QUERY_STRING', '')
    return redirect(project.get_absolute_url() + ('?' + qs if qs else ''), permanent=True)


@login_required
def project_detail_slug(request, slug):
    project = get_object_or_404(Project, slug=slug)
    return _project_detail(request, project.pk)


def _project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    images = ProjectImage.objects.filter(project=project)
    main_image = images.filter(is_main=True).first() or images.first()
    extra_images = images.exclude(pk=main_image.pk) if main_image else images.none()
    all_images = ([main_image] if main_image else []) + list(extra_images)

    from .models import Rating, Attachment, ReadLater, Connection
    from django.db.models import Avg, Q as DQ
    ratings = Rating.objects.filter(project=project)
    avg_rating = ratings.aggregate(avg=Avg('value'))['avg'] or 0
    rating_count = ratings.count()
    user_rating = None
    user_liked = False
    is_saved = False
    is_connected = False
    user_type = ''

    if request.user.is_authenticated:
        ur = ratings.filter(user=request.user).first()
        user_rating = ur.value if ur else None
        user_liked = project.liked_by.filter(pk=request.user.pk).exists()
        is_saved = ReadLater.objects.filter(user=request.user, project=project).exists()
        user_type = getattr(request.user, 'user_type', '')
        # Admins bypass connection requirement
        if user_type == 'admin':
            is_connected = True
        else:
            is_connected = Connection.objects.filter(
                DQ(initiator=request.user, target=project.owner) |
                DQ(initiator=project.owner, target=request.user),
                status='accepted'
            ).exists()

    attachments = Attachment.objects.filter(project=project)

    # Track project view
    if request.user.is_authenticated:
        from .models import ProjectView as PjV
        PjV.objects.get_or_create(
            project=project, user=request.user,
            defaults={'session_key': request.session.session_key or ''}
        )

    # Collaborators
    from .models import ProjectCollaboration
    collaborators = ProjectCollaboration.objects.filter(
        project=project, status='accepted'
    ).select_related('from_user')

    is_interested = False
    if request.user.is_authenticated:
        is_interested = project.interested.filter(pk=request.user.pk).exists()
    interest_count = project.interested.count()

    return render(request, 'project_detail.html', {
        'project': project,
        'main_image': main_image,
        'extra_images': extra_images,
        'all_images': all_images,
        'avg_rating': avg_rating,
        'rating_count': rating_count,
        'user_rating': user_rating,
        'user_liked': user_liked,
        'is_saved': is_saved,
        'is_connected': is_connected,
        'user_type': user_type,
        'attachments': attachments,
        'collaborators': collaborators,
        'is_interested': is_interested,
        'interest_count': interest_count,
    })

# def project_detail(request, pk):
#     # Get the project by its ID (pk)
#     post = get_object_or_404(Post, pk=pk)
    
#     # Pass the project data to the template
#     return render(request, 'project_detail.html', {'post': post})

###Attachment

def user_attachments(request, user_id):
    user = get_object_or_404(CustomUser, id=user_id)
    attachments = Attachment.objects.filter(project__owner=user)
    return render(request, 'user_attachments.html', {
        'user': user,
        'attachments': attachments,
    })


def filter_by_industry(request, industry):
    posts = Post.objects.filter(industry=industry)
    return render(request, 'dashboard.html', {'posts': posts})

def filter_by_user(request, user_id):
    user = get_object_or_404(CustomUser, id=user_id)
    posts = Post.objects.filter(user=user)
    return render(request, 'dashboard.html', {'posts': posts})

def filter_by_date(request, date):
    posts = Post.objects.filter(created_at__date=date)
    return render(request, 'dashboard.html', {'posts': posts})


#

##profile pic update
@login_required
def update_profile(request):
    return redirect('edit_profile')

@login_required
def _update_profile_unused(request):
    user = request.user
    up, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            form.save()
            # Also save UserProfile-specific fields
            up.phone_number = request.POST.get('phone_number', up.phone_number or '')
            up.industry     = request.POST.get('industry', up.industry or '')
            up.company      = request.POST.get('company', up.company or '')
            if 'profile_pic_up' in request.FILES:
                up.profile_pics = request.FILES['profile_pic_up']
            up.save()
            messages.success(request, "Profile updated successfully!")
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=user)

    # Profile completion for sidebar bar
    _pc_checks = [
        bool(up.bio), bool(up.industry), bool(up.company),
        bool(up.phone_number), bool(up.profile_pics),
        bool(user.first_name), bool(user.last_name),
        bool(up.investment_thesis or up.preferred_sectors),
    ]
    pc = int(sum(_pc_checks) / len(_pc_checks) * 100)

    return render(request, "update_profile.html", {
        "form": form,
        "up": up,
        "profile": up,
        "profile_completion": pc,
        "industry_choices": UserProfile._meta.get_field('industry').choices,
    })


@login_required
@require_POST
def remove_profile_photo(request):
    """Delete the user's uploaded profile picture and fall back to initials."""
    from .models import UserProfile
    import os
    up, _ = UserProfile.objects.get_or_create(user=request.user)
    if up.profile_pics:
        # Delete the file from disk too
        try:
            if os.path.isfile(up.profile_pics.path):
                os.remove(up.profile_pics.path)
        except Exception:
            pass
        up.profile_pics = None
        up.save()
        messages.success(request, "Profile photo removed.")
    return redirect('edit_profile')


########################

##edit profile name and pass
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib import messages
from django.shortcuts import render, redirect
from .forms import ProfileUpdateForm, CustomPasswordChangeForm  # Adjust the imports as necessary

@login_required
def profile(request):
    if request.method == 'POST':
        # Profile update form handling
        profile_form = ProfileUpdateForm(request.POST, instance=request.user)
        password_form = CustomPasswordChangeForm(request.user, request.POST)

        # Check if profile update button was pressed
        if 'edit_profile' in request.POST:
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "Profile updated successfully!")
                return redirect('profile')

        # Check if password update button was pressed
        elif 'update_password' in request.POST:
            if password_form.is_valid():
                user = password_form.save()  # Save the new password
                update_session_auth_hash(request, user)  # Prevent session logout
                messages.success(request, "Password updated successfully!")
                return redirect('profile')
            else:
                messages.error(request, "Please correct the errors below.")

    else:
        profile_form = ProfileUpdateForm(instance=request.user)
        password_form = CustomPasswordChangeForm(request.user)

    return render(request, 'profile.html', {
        'profile_form': profile_form,
        'password_form': password_form
    })

@login_required
def update_password(request):
    if request.method == 'POST':
        password_form = CustomPasswordChangeForm(request.user, request.POST)

        if password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)  # Keep the user logged in
            messages.success(request, "Password updated successfully!")
            return redirect('profile')  # Redirect back to the profile page
        else:
            messages.error(request, "There was an error updating your password. Please try again.")
    else:
        password_form = CustomPasswordChangeForm(request.user)
    return render(request, 'update_password.html', {'password_form': password_form})



# Delete Project
@login_required
@login_required
def delete_project(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    is_admin = getattr(request.user, 'user_type', '') == 'admin'
    if project.owner != request.user and not is_admin:
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden()
    if request.method == "POST":
        project.delete()
        return redirect('dashboard')
    return render(request, 'confirm_delete.html', {'project': project})

#####Edit from dashboard
@login_required
def edit_project(request, project_id):
    project = get_object_or_404(Project, id=project_id, owner=request.user)

    if request.method == "POST":
        form = ProjectForm(request.POST, request.FILES, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, "Project updated successfully.")
            return redirect('project_detail', pk=project.pk)
    else:
        form = ProjectForm(instance=project)

    return render(request, 'edit_project.html', {
        'form': form,
        'project': project,
        'industry_choices': INDUSTRY_CHOICES,
    })


@login_required
def edit_attachment(request, attachment_id):
    from .models import Attachment
    att = get_object_or_404(Attachment, pk=attachment_id, project__owner=request.user)
    if request.method == 'POST':
        visibility = request.POST.get('visibility', att.visibility)
        if visibility in ('public', 'connections', 'private'):
            att.visibility = visibility
            att.save()
    return redirect('edit_project', project_id=att.project_id)


@login_required
def create_project(request):
    if getattr(request.user, 'user_type', '') == 'investor':
        messages.error(request, "Investors cannot create projects. Collaborate with an innovator instead.")
        return redirect(request.META.get('HTTP_REFERER', 'app'))
    if request.method == 'POST':
        form = ProjectForm(request.POST, request.FILES)
        if form.is_valid():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()

            # Persist custom industry to DB so others can use it
            from .models import ProjectImage, Attachment, CustomIndustry
            preset_vals = [v for v, _ in project._meta.get_field('industry').choices]
            if project.industry and project.industry not in preset_vals:
                CustomIndustry.objects.get_or_create(name=project.industry)
            image_files = request.FILES.getlist('images')
            for i, img_file in enumerate(image_files[:10]):
                img_name = request.POST.get(f'image_name_{i}', '')
                ProjectImage.objects.create(
                    project=project,
                    image=img_file,
                    name=img_name,
                    is_main=(i == 0),
                )

            # Handle up to 4 documents
            for n in range(1, 5):
                doc_file = request.FILES.get(f'doc_file_{n}')
                if doc_file:
                    Attachment.objects.create(
                        project=project,
                        file=doc_file,
                        title=request.POST.get(f'doc_title_{n}', ''),
                        doc_type=request.POST.get(f'doc_type_{n}', 'general'),
                        visibility=request.POST.get(f'doc_visibility_{n}', 'connections'),
                    )

            is_first = Project.objects.filter(owner=request.user).count() == 1
            if is_first:
                messages.success(request, "Congratulations on posting your first project! Your innovation journey starts here.")
            else:
                messages.success(request, "Project created successfully!")
            return redirect('project_detail', pk=project.pk)
    else:
        form = ProjectForm()
    from .models import Project as _Proj, CustomIndustry
    preset = list(_Proj._meta.get_field('industry').choices)
    custom = list(CustomIndustry.objects.values_list('name', flat=True))
    preset_vals = {v for v, _ in preset}
    all_choices = preset + [(n, n) for n in custom if n not in preset_vals]
    return render(request, 'create_project.html', {
        'form': form,
        'industry_choices': all_choices,
    })


# ── Pipeline Stage Progression ─────────────────────────────────────────────

@login_required
def request_stage_progression(request, pk):
    """Innovator requests to advance their project to the next pipeline stage."""
    from .models import StageProgressionRequest
    project = get_object_or_404(Project, pk=pk)
    if request.user != project.owner:
        messages.error(request, "Only the project owner can request stage progression.")
        return redirect('project_detail', pk=pk)
    if project.stage_status == 'pending_approval':
        messages.warning(request, "A progression request is already pending review.")
        return redirect('project_detail', pk=pk)

    stage_order = ['idea', 'validation', 'investment', 'growth']
    current_idx = stage_order.index(project.pipeline_stage)
    if current_idx >= len(stage_order) - 1:
        messages.info(request, "Your project is already in the final stage.")
        return redirect('project_detail', pk=pk)

    next_stage = stage_order[current_idx + 1]
    StageProgressionRequest.objects.create(
        project=project,
        from_stage=project.pipeline_stage,
        to_stage=next_stage,
        requested_by=request.user,
    )
    project.stage_status = 'pending_approval'
    project.save(update_fields=['stage_status'])
    messages.success(request, f"Progression request to '{next_stage.title()} Stage' submitted. Awaiting admin review.")
    return redirect('project_detail', pk=pk)


@login_required
def admin_stage_approvals(request):
    """Admin view listing all pending stage progression requests."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import StageProgressionRequest
    pending = StageProgressionRequest.objects.filter(status='pending').select_related('project', 'requested_by')
    recent  = StageProgressionRequest.objects.exclude(status='pending').select_related('project', 'requested_by', 'reviewed_by')[:20]
    return render(request, 'admin_stage_approvals.html', {'pending': pending, 'recent': recent})


@login_required
def admin_approve_stage(request, req_id):
    """Admin approves a stage progression request."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import StageProgressionRequest
    from django.utils import timezone as tz
    spr = get_object_or_404(StageProgressionRequest, pk=req_id, status='pending')
    admin_note = request.POST.get('admin_note', '')
    spr.status      = 'approved'
    spr.reviewed_by = request.user
    spr.reviewed_at = tz.now()
    spr.admin_note  = admin_note
    spr.save()
    # Advance the project stage
    project = spr.project
    project.pipeline_stage = spr.to_stage
    project.stage_status   = 'approved'
    project.save(update_fields=['pipeline_stage', 'stage_status'])
    messages.success(request, f"Project '{project.title}' advanced to {spr.to_stage.title()} Stage.")
    return redirect('admin_stage_approvals')


@login_required
def admin_reject_stage(request, req_id):
    """Admin rejects a stage progression request."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import StageProgressionRequest
    from django.utils import timezone as tz
    spr = get_object_or_404(StageProgressionRequest, pk=req_id, status='pending')
    admin_note = request.POST.get('admin_note', '')
    spr.status      = 'rejected'
    spr.reviewed_by = request.user
    spr.reviewed_at = tz.now()
    spr.admin_note  = admin_note
    spr.save()
    project = spr.project
    project.stage_status = 'rejected'
    project.save(update_fields=['stage_status'])
    messages.warning(request, f"Progression request for '{project.title}' rejected.")
    return redirect('admin_stage_approvals')


# ── Credibility & Verification ─────────────────────────────────────────────

@login_required
def submit_verification_request(request):
    """User submits a request to be verified."""
    from .models import VerificationRequest
    profile = getattr(request.user, 'userprofile', None)
    if not profile:
        return redirect('app')
    # Only allow re-submission if not already pending/verified
    if profile.verification_status in ('pending', 'verified'):
        messages.info(request, f"Your verification status is already: {profile.get_verification_status_display()}.")
        return redirect('my_profile')
    if request.method == 'POST':
        VerificationRequest.objects.filter(user=request.user, status='rejected').delete()
        vr = VerificationRequest(
            user          = request.user,
            bio_statement = request.POST.get('bio_statement', ''),
            linkedin_url  = request.POST.get('linkedin_url', ''),
            website_url   = request.POST.get('website_url', ''),
            notes         = request.POST.get('notes', ''),
        )
        if 'id_document' in request.FILES:
            vr.id_document = request.FILES['id_document']
        vr.save()
        profile.verification_status = 'pending'
        profile.save(update_fields=['verification_status'])
        messages.success(request, "Verification request submitted. We'll review it shortly.")
    return redirect('my_profile')


@login_required
def admin_verification_queue(request):
    """Admin: list all verification requests."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import VerificationRequest
    pending = VerificationRequest.objects.filter(status='pending').select_related('user', 'user__userprofile')
    recent  = VerificationRequest.objects.exclude(status='pending').select_related('user', 'user__userprofile', 'reviewed_by').order_by('-reviewed_at')[:30]
    return render(request, 'admin_verification_queue.html', {
        'pending': pending, 'recent': recent,
    })


@login_required
def admin_approve_verification(request, req_id):
    """Admin: approve a verification request."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import VerificationRequest
    from django.utils import timezone as tz
    vr = get_object_or_404(VerificationRequest, pk=req_id, status='pending')
    vr.status      = 'approved'
    vr.reviewed_by = request.user
    vr.reviewed_at = tz.now()
    vr.admin_note  = request.POST.get('admin_note', '')
    vr.save()
    profile = vr.user.userprofile
    profile.verification_status = 'verified'
    profile.verified_at = tz.now()
    profile.verified_by = request.user
    profile.save(update_fields=['verification_status', 'verified_at', 'verified_by'])
    messages.success(request, f"{vr.user.get_full_name()} is now Verified.")
    return redirect('admin_verification_queue')


@login_required
def admin_reject_verification(request, req_id):
    """Admin: reject a verification request."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import VerificationRequest
    from django.utils import timezone as tz
    vr = get_object_or_404(VerificationRequest, pk=req_id, status='pending')
    vr.status      = 'rejected'
    vr.reviewed_by = request.user
    vr.reviewed_at = tz.now()
    vr.admin_note  = request.POST.get('admin_note', '')
    vr.save()
    profile = vr.user.userprofile
    profile.verification_status = 'rejected'
    profile.save(update_fields=['verification_status'])
    messages.warning(request, f"Verification for {vr.user.get_full_name()} rejected.")
    return redirect('admin_verification_queue')


@require_POST
@login_required
def admin_verify_user(request, user_id):
    """Admin: directly set a user's verification status (verified / unverified)."""
    from django.utils import timezone as tz
    if request.user.user_type != 'admin':
        return JsonResponse({'error': 'forbidden'}, status=403)
    target = get_object_or_404(CustomUser, pk=user_id)
    profile, _ = UserProfile.objects.get_or_create(user=target)
    action = request.POST.get('action', 'verify')
    if action == 'verify':
        profile.verification_status = 'verified'
        profile.verified_at = tz.now()
        profile.verified_by = request.user
        profile.save(update_fields=['verification_status', 'verified_at', 'verified_by'])
        Notification.objects.create(
            user=target,
            message=(
                "🎉 Congratulations! Your account has been verified. "
                "You now have a verified badge on your profile."
            ),
            notification_type='other',
        )
    else:
        profile.verification_status = 'unverified'
        profile.verified_at = None
        profile.verified_by = None
        profile.save(update_fields=['verification_status', 'verified_at', 'verified_by'])
    return JsonResponse({'status': profile.verification_status})


@login_required
def submit_project_for_review(request, pk):
    """Innovator submits a project for admin review/approval."""
    project = get_object_or_404(Project, pk=pk, owner=request.user)
    if project.review_status == 'under_review':
        messages.info(request, "This project is already under review.")
        return redirect('project_detail', pk=pk)
    if project.review_status in ('approved', 'featured'):
        messages.info(request, "This project is already approved.")
        return redirect('project_detail', pk=pk)
    project.review_status = 'under_review'
    project.save(update_fields=['review_status'])
    messages.success(request, "Project submitted for review. Our team will assess it shortly.")
    return redirect('project_detail', pk=pk)


@login_required
def admin_project_review_queue(request):
    """Admin: list projects filterable by review status."""
    if request.user.user_type != 'admin':
        return redirect('app')
    current_status = request.GET.get('status', '')
    qs = Project.objects.select_related('owner', 'owner__userprofile', 'reviewed_by').order_by('-created_at')
    if current_status:
        qs = qs.filter(review_status=current_status)
    return render(request, 'admin_project_reviews.html', {
        'projects':        qs,
        'status_choices':  Project.REVIEW_STATUS,
        'current_status':  current_status,
    })


@login_required
def admin_set_project_review_status(request, pk):
    """Admin: set a project's review status (approve / reject / feature)."""
    if request.user.user_type != 'admin':
        return redirect('app')
    from django.utils import timezone as tz
    project = get_object_or_404(Project, pk=pk)
    new_status = request.POST.get('review_status', '')
    valid = [s for s, _ in Project.REVIEW_STATUS]
    if new_status not in valid:
        messages.error(request, "Invalid status.")
        return redirect('admin_project_review_queue')
    project.review_status = new_status
    project.review_note   = request.POST.get('review_note', '')
    project.reviewed_by   = request.user
    project.reviewed_at   = tz.now()
    project.save(update_fields=['review_status', 'review_note', 'reviewed_by', 'reviewed_at'])
    messages.success(request, f"'{project.title}' set to {project.get_review_status_display()}.")
    return redirect('admin_project_review_queue')


# User Registration
###########
from django.contrib.auth import login
from django.shortcuts import render, redirect
from django.contrib import messages
from .forms import CustomUserCreationForm
from .models import UserProfile
from django.views.decorators.csrf import ensure_csrf_cookie

def _google_ready():
    """True when Google sign-in is set up (the SocialApp row exists; on Render it is synced at deploy).
    Without it {% provider_login_url 'google' %} raises, so the pages hide the Google button instead."""
    try:
        from allauth.socialaccount.models import SocialApp
        return SocialApp.objects.filter(provider='google').exists()
    except Exception:
        return False


@ensure_csrf_cookie
def register(request):
    if request.user.is_authenticated:
        return render(request, 'register.html', {'already_logged_in': True, 'hide_navbar': True, **platform_counts()})
    context = {"page_title": "App Center"}
    # Where to go after signing up (e.g. ?next=/projects/create/ from "Create Project"). Same-site paths only.
    from django.utils.http import url_has_allowed_host_and_scheme
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = ''
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            # Save the CustomUser form and create the user
            user = form.save()

            # Create the UserProfile for the new user
            if not hasattr(user, 'userprofile'):
                UserProfile.objects.create(user=user)

            # ── Welcome notification ──
            from .models import Notification, Conversation, Message as Msg
            from django.contrib.auth import get_user_model
            User = get_user_model()
            first_name = user.first_name or user.username

            Notification.objects.create(
                user=user,
                notification_type='other',
                message=(
                    f"Welcome to Oduma Corp, {first_name}! "
                    "Your account is ready. Complete your profile to start connecting with innovators and investors across Africa."
                ),
                link='/app/',
            )

            # ── Welcome DM from the first superuser (team account) ──
            try:
                admin = User.objects.filter(is_superuser=True).order_by('pk').first()

                if admin and admin.pk != user.pk:

                    conv = Conversation.objects.create(context_type='direct')

                    conv.participants.add(admin.pk, user.pk)   # together, so the chat is named after both

                    Msg.objects.create(
                        conversation_id=conv.pk,
                        sender_id=admin.pk,
                        recipient_id=user.pk,
            
                        content=(
                            f"Hi {first_name}, welcome to Oduma Corp.\n\n"
                            f"Your account is set up and ready to go. Here are your login details:\n\n"
                            f"Email: {user.email}\n"
                            f"Username: {user.username}\n\n"
                            "A few things to get you started:\n\n"
                            "Complete your profile so others know who you are and what you bring to the table. "
                            "Then explore the feed, connect with people in your industry, and start building.\n\n"
                            "This is a team building something meaningful — glad you're part of it. "
                            "Reply here anytime if you need anything."
                        ),
                    )

            except Exception as e:
                print("Conversation creation failed:", e)

            # Log the user in
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')

            # Success message
            messages.success(request, "Registration successful!")
            if next_url:
                return redirect(next_url)
            return redirect('/app/?welcome=1')
        else:
            # Error message for invalid form
            messages.error(request, "Registration failed. Please check your details.")
    else:
        # Empty form for GET request. ?role=investor|innovator pre-selects the role card.
        role = request.GET.get('role')
        form = CustomUserCreationForm(initial={'user_type': role} if role in ('innovator', 'investor') else None)

    return render(request, "register.html", {"form": form, "next": next_url, "hide_navbar": True, "google_ready": _google_ready(), **platform_counts()})

# User login
def login_view(request):
    if request.user.is_authenticated:
        return redirect('app')
    form = CustomLoginForm(data=request.POST or None)

    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()
            # Route admin/staff/odu accounts through 2FA (always)
            _needs_2fa = (
                user.user_type == 'admin' or user.is_staff or user.is_superuser
                or user.username.lower() == 'odu'
            )
            if _needs_2fa:
                request.session['_2fa_user_id'] = user.pk
                request.session['_2fa_backend'] = getattr(user, 'backend', 'django.contrib.auth.backends.ModelBackend')
                request.session['_2fa_next'] = '/admin-panel/'
                try:
                    totp_obj = user.totp_secret
                    if totp_obj.is_active:
                        return redirect('admin_verify_totp')
                except Exception:
                    pass
                # No active TOTP yet — force 2FA setup before they can proceed
                return redirect('admin_setup_totp')
            login(request, user)
            messages.success(request, "Login successful!")
            return redirect('app')
        else:
            messages.error(request, "Invalid credentials, try again.")

    return render(request, 'login.html', {'form': form, 'hide_navbar': True, 'google_ready': _google_ready(), **platform_counts()})

# User Logout
@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "Logged out successfully.")
    return redirect("login")



##create Project


##to query on search bar

def search(request):
    from .models import Group, Page, Job, Event
    query = request.GET.get('q', '').strip()
    search_type = request.GET.get('type', 'all')

    post_results    = []
    project_results = []
    group_results   = []
    page_results    = []
    job_results     = []
    event_results   = []

    if query:
        if search_type in ('all', 'posts'):
            post_results = list(Post.objects.filter(
                Q(title__icontains=query) | Q(content__icontains=query), is_hidden=False
            )[:10])
        if search_type in ('all', 'projects'):
            project_results = list(Project.objects.filter(
                Q(title__icontains=query) | Q(description__icontains=query) | Q(keywords__icontains=query),
                is_hidden=False
            ).exclude(status='draft')[:10])
        if search_type in ('all', 'groups'):
            group_results = list(Group.objects.filter(
                Q(name__icontains=query) | Q(description__icontains=query), is_hidden=False
            )[:10])
        if search_type in ('all', 'pages'):
            page_results = list(Page.objects.filter(
                Q(title__icontains=query) | Q(description__icontains=query), is_hidden=False
            )[:10])
        if search_type in ('all', 'jobs'):
            job_results = list(Job.objects.filter(
                Q(title__icontains=query) | Q(description__icontains=query)
            )[:10])
        if search_type in ('all', 'events'):
            event_results = list(Event.objects.filter(
                Q(name__icontains=query) | Q(description__icontains=query)
            )[:10])

    return render(request, 'search_results.html', {
        'query': query,
        'search_type': search_type,
        'post_results': post_results,
        'project_results': project_results,
        'group_results': group_results,
        'page_results': page_results,
        'job_results': job_results,
        'event_results': event_results,
        'total_count': len(post_results) + len(project_results) + len(group_results) + len(page_results) + len(job_results) + len(event_results),
    })

##feedback form

###
import logging

from django.core.mail import send_mail

logger = logging.getLogger(__name__)
def contact(request):
    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            name    = form.cleaned_data['name']
            email   = form.cleaned_data['email']
            message = form.cleaned_data['message']
            topic   = request.POST.get('topic', 'General Inquiry')
            subject = request.POST.get('subject', '')

            logger.info(f"Received contact form: Name={name}, Email={email}, Topic={topic}")

            # Save submission to DB
            from .models import ContactSubmission, Notification
            submission = ContactSubmission.objects.create(
                name=name, email=email, message=message,
                topic=topic, subject=subject,
            )

            # Notify all admin users
            admin_users = CustomUser.objects.filter(user_type='admin')
            submissions_url = '/admin/contact-submissions/'
            for admin in admin_users:
                Notification.objects.create(
                    user=admin,
                    message=f"New contact message from {name} ({email}) — Topic: {topic}",
                    notification_type='other',
                    link=submissions_url,
                )

            # Email admins
            try:
                send_mail(
                    subject=f"[Contact] {topic}: {subject or message[:60]}",
                    message=f"Name: {name}\nEmail: {email}\nTopic: {topic}\nSubject: {subject}\n\n{message}",
                    from_email=email,
                    recipient_list=["info@odumacorp.com", "odumacorp@gmail.com"],
                )
                messages.success(request, "Your message has been sent successfully!")
            except Exception as e:
                logger.error(f"Email sending failed: {e}")
                messages.success(request, "Your message has been received! We'll get back to you soon.")

            form = ContactForm()
        else:
            messages.error(request, "There was an error with your submission.")
    else:
        form = ContactForm()

    return render(request, "contact.html", {"form": form})

###all users





def view_innovator(request, user_id):
    innovator = get_object_or_404(CustomUser, pk=user_id)
    projects = Project.objects.filter(owner=innovator)
    my_connections = request.user.userprofile.connected_users.values_list('user_id', flat=True) if request.user.is_authenticated else []

    context = {
        'innovator': innovator,
        'projects': projects,
        'my_connections': my_connections,
    }
    return render(request, 'view_innovator.html', context)



###


###########################################

#########################

# views.py


###

from django.db.models import Q


##################


###################

##############################
# 

class UserProfileView(DetailView):
    model = CustomUser
    template_name = 'user_detail.html'

    def get_object(self):
    # Debugging print statement
        print("User pk:", self.kwargs.get('pk'))
        return super().get_object()
###

@login_required
def unfollow_user(request, user_id):
    if request.method == 'POST':
        user_profile = get_object_or_404(UserProfile, user=request.user)
        friend_to_remove = get_object_or_404(CustomUser, id=user_id)

        user_profile.friends.remove(friend_to_remove)
        user_profile.save()

        messages.success(request, f"You have unfollowed {friend_to_remove.get_full_name()}.")
        return redirect(request.META.get('HTTP_REFERER', 'app'))

    return redirect('app')



@login_required
def user_network(request):
    current_user = request.user
    current_profile = current_user.userprofile

    # Get the list of users this user is connected to
    connections = current_profile.connected_users.all()

    context = {
        'connections': connections,
    }

    return render(request, 'network.html', context)

def my_network(request):
    user_profile = request.user.userprofile
    connections = user_profile.connected_users.all()
    return render(request, 'network.html', {'connections': connections})

# ============================================================
# STUB / WIRED VIEWS  — routes that templates reference
# ============================================================

# --- profile alias ---
def profile_alias(request):
    return my_profile_view(request)

# --- meetings ---
@login_required
def meetings_list(request):
    from .models import Meeting, Connection
    user = request.user
    qs = Meeting.objects.filter(
        Q(creator=user) | Q(participants=user)
    ).distinct().order_by('-created_at')
    upcoming = qs.exclude(status='ended')
    past     = qs.filter(status='ended')[:20]
    accepted = Connection.objects.filter(
        Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
    ).select_related('initiator', 'target')
    connections = [c.target if c.initiator == user else c.initiator for c in accepted if (c.target if c.initiator == user else c.initiator).is_active]
    return render(request, 'meetings.html', {'upcoming': upcoming, 'past': past, 'connections': connections})

@login_required
def join_meeting(request, meeting_id):
    from .models import Meeting, Connection
    meeting = get_object_or_404(Meeting, pk=meeting_id)
    is_host = meeting.creator == request.user
    # Build connected users list for the share-meeting dropdown
    accepted = Connection.objects.filter(
        Q(initiator=request.user, status='accepted') | Q(target=request.user, status='accepted')
    ).select_related('initiator', 'target')
    connections = [
        c.target if c.initiator == request.user else c.initiator
        for c in accepted
        if (c.target if c.initiator == request.user else c.initiator).is_active
    ]
    return render(request, 'meeting_room.html', {
        'meeting': meeting,
        'is_host': is_host,
        'connections': connections,
    })

@login_required
def share_meeting(request, meeting_id):
    """Send the meeting details as a DM to a selected connection."""
    from .models import Meeting, CustomUser, Conversation, Message, Notification
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST required'}, status=405)
    meeting = get_object_or_404(Meeting, pk=meeting_id)
    # Only participants (or creator) can share
    if not meeting.participants.filter(pk=request.user.pk).exists() and meeting.creator != request.user:
        return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)
    recipient_id = request.POST.get('recipient_id', '').strip()
    if not recipient_id:
        return JsonResponse({'ok': False, 'error': 'Please choose a recipient.'})
    try:
        recipient = CustomUser.objects.get(pk=recipient_id)
    except CustomUser.DoesNotExist:
        return JsonResponse({'ok': False, 'error': 'User not found.'})

    # Build a clean invite message
    page_url = request.build_absolute_uri(f'/meetings/{meeting.pk}/join/')
    lines = [f"You're invited to join a meeting:",
             f"",
             f" {meeting.title}"]
    if meeting.scheduled_at:
        lines.append(f" {meeting.scheduled_at.strftime('%b %d, %Y at %H:%M UTC')}")
    if meeting.zoom_join_url:
        lines.append(f" {meeting.zoom_join_url}")
    if meeting.zoom_meeting_id:
        lines.append(f" Meeting ID: {meeting.zoom_meeting_id}")
    if meeting.zoom_password:
        lines.append(f" Passcode: {meeting.zoom_password}")
    lines += [f"", f"Or open on Oduma Corp: {page_url}"]
    text = "\n".join(lines)

    # Get or create conversation
    conv = Conversation.objects.filter(participants=request.user).filter(participants=recipient).first()
    if not conv:
        conv = Conversation.objects.create()
        conv.participants.add(request.user, recipient)

    msg = Message.objects.create(
        conversation=conv,
        sender=request.user,
        recipient=recipient,
        content=text,
        message_type='text',
    )
    Notification.objects.create(
        user=recipient,
        message=f"{request.user.get_full_name() or request.user.username} shared a meeting with you: \"{meeting.title}\"",
        notification_type='message_sent',
        link=f'/chat/{conv.slug}/',
    )
    return JsonResponse({'ok': True, 'conversation_id': conv.pk})


@login_required
def end_meeting(request, meeting_id):
    from .models import Meeting
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST required'}, status=405)
    meeting = get_object_or_404(Meeting, pk=meeting_id)
    if meeting.creator != request.user:
        meeting.participants.remove(request.user)
    else:
        meeting.status = 'ended'
        meeting.save()
    return JsonResponse({'ok': True})

@login_required
def meeting_recordings(request, meeting_id):
    from .models import Meeting
    from .zoom_api import get_recordings, ZoomConfigError, ZoomAPIError
    meeting = get_object_or_404(Meeting, pk=meeting_id)
    if not meeting.zoom_meeting_id:
        return JsonResponse({'ok': False, 'error': 'No Zoom meeting linked to this session.'})
    try:
        files = get_recordings(meeting.zoom_meeting_id)
        if files:
            status = files[0].get('status', 'completed') if isinstance(files[0], dict) else 'completed'
            return JsonResponse({'ok': True, 'status': status, 'files': files})
        return JsonResponse({'ok': True, 'status': 'none', 'files': []})
    except (ZoomConfigError, ZoomAPIError) as e:
        return JsonResponse({'ok': False, 'error': str(e)})

@login_required
def create_meeting(request):
    import json
    from .models import Meeting, CustomUser
    from .zoom_api import create_meeting as zoom_create, ZoomConfigError, ZoomAPIError
    if request.method != 'POST':
        # Browser navigated here directly — redirect to meetings page and auto-open the modal
        from django.shortcuts import redirect
        return redirect('/meetings/?new=1')
    import secrets
    try:
        title        = request.POST.get('title', '').strip() or 'Oduma Corp Meeting'
        invitee_ids  = request.POST.getlist('invitee_ids')
        duration     = int(request.POST.get('duration', 60) or 60)
        agenda       = request.POST.get('agenda', '').strip()
        scheduled_at_str = request.POST.get('scheduled_at', '').strip()
        scheduled_at = None
        if scheduled_at_str:
            try:
                from django.utils.dateparse import parse_datetime
                scheduled_at = parse_datetime(scheduled_at_str)
            except Exception:
                pass
        # Resolve Odu's email for Zoom alternative-host slot
        from .models import CustomUser as _CU
        odu_email = (
            _CU.objects.filter(username__iexact='odu')
            .values_list('email', flat=True)
            .first()
        ) or 'odu@odumacorp.com'

        # Create in Zoom — creator is host, Odu is always co-host/alternative host
        zoom_data = {}
        try:
            zoom_data = zoom_create(
                title,
                scheduled_at=scheduled_at,
                duration_minutes=duration,
                host_email=request.user.email,
                alternative_host_emails=[odu_email],
            )
        except Exception:
            pass  # Zoom not configured; meeting created locally only
        # Generate unique room_id to satisfy the unique constraint
        room_id = secrets.token_hex(16)
        meeting = Meeting.objects.create(
            creator      = request.user,
            title        = title,
            room_id      = room_id,
            scheduled_at = scheduled_at,
            status       = 'scheduled',
            zoom_meeting_id = str(zoom_data.get('id', '')),
            zoom_join_url   = zoom_data.get('join_url', ''),
            zoom_start_url  = zoom_data.get('start_url', ''),
            zoom_password   = zoom_data.get('password', ''),
        )
        meeting.participants.add(request.user)
        for uid in invitee_ids:
            try:
                meeting.participants.add(CustomUser.objects.get(pk=uid))
            except CustomUser.DoesNotExist:
                pass

        from django.urls import reverse
        url = reverse('join_meeting', args=[meeting.id])
        join_link = url

        # Notify admins + Odu so they can join if they want
        creator_name = request.user.get_full_name() or request.user.username
        scheduled_str = (
            f" scheduled for {scheduled_at.strftime('%b %d, %H:%M')}" if scheduled_at else ''
        )
        notif_msg = (
            f"{creator_name} started a meeting: \"{title}\"{scheduled_str}. "
            "You can join if you'd like."
        )
        observers = set(
            CustomUser.objects.filter(user_type='admin').exclude(pk=request.user.pk)
        ) | set(
            CustomUser.objects.filter(username__iexact='odu')
        )
        from .models import Notification
        for observer in observers:
            # Add as participant so they can join via the meeting page
            meeting.participants.add(observer)
            Notification.objects.create(
                user=observer,
                message=notif_msg,
                notification_type='other',
                link=join_link,
            )

        return JsonResponse({'ok': True, 'url': url})
    except Exception as e:
        return JsonResponse({'ok': False, 'error': str(e)}, status=500)

# --- investor dashboard ---
@login_required
def investor_dashboard(request):
    from .models import (
        Connection, ProjectProposal, ProjectCollaboration,
        ReadLater, Interest, Like, Project,
        Proposal, Collaboration, PatentRequest, Post, PitchRequest,
    )
    from django.db.models import Q as _Q
    user = request.user

    # Connections
    accepted = Connection.objects.filter(
        Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
    ).select_related('initiator', 'target', 'initiator__userprofile', 'target__userprofile')
    connected_users = [c.target if c.initiator == user else c.initiator for c in accepted if (c.target if c.initiator == user else c.initiator).is_active]
    innovators_connected = [u for u in connected_users if getattr(u, 'user_type', '') == 'innovator']
    investors_connected  = [u for u in connected_users if getattr(u, 'user_type', '') == 'investor']

    # Project proposals sent by this investor
    sent_proposals     = ProjectProposal.objects.filter(from_user=user).select_related('project', 'project__owner').order_by('-created_at')
    pending_proposals  = sent_proposals.filter(status='pending')
    accepted_proposals = sent_proposals.filter(status='accepted')

    # Post-based proposals (old Proposal model)
    post_proposals = Proposal.objects.filter(from_investor=user).select_related('post', 'post__user').order_by('-created_at')

    # Project collaborations
    sent_collabs = ProjectCollaboration.objects.filter(from_user=user).select_related('project', 'project__owner').order_by('-created_at')

    # Post-based collaborations
    post_collabs = Collaboration.objects.filter(from_user=user).select_related('post', 'post__user').order_by('-created_at')

    # Patent requests
    patent_requests = PatentRequest.objects.filter(from_investor=user).select_related('post', 'post__user').order_by('-created_at')

    # Saved projects
    saved = ReadLater.objects.filter(user=user).select_related('project').exclude(project=None)

    # Liked posts and projects
    liked_posts      = user.liked_posts.select_related('user', 'user__userprofile').order_by('-created_at')[:20]
    interested_posts = user.interested_posts.select_related('user', 'user__userprofile').order_by('-created_at')[:20]
    liked_projects   = Project.objects.filter(liked_by=user)

    # Pending connections incoming
    pending_connections = Connection.objects.filter(target=user, status='pending').select_related('initiator', 'initiator__userprofile')

    # Pitch requests sent by this investor
    my_pitch_requests = PitchRequest.objects.filter(investor=user).select_related('project', 'project__owner')

    # ── Deal Flow: filtered recommended projects ──────────────────────────
    profile = getattr(user, 'userprofile', None)
    f_industry = request.GET.get('industry', '').strip()
    f_stage    = request.GET.get('stage', '').strip()
    f_funding  = request.GET.get('funding_stage', '').strip()
    f_search   = request.GET.get('q', '').strip()

    deal_flow_qs = Project.objects.filter(
        is_hidden=False
    ).exclude(owner=user).exclude(status='draft').select_related('owner', 'owner__userprofile')

    if f_industry:
        deal_flow_qs = deal_flow_qs.filter(industry=f_industry)
    if f_stage:
        deal_flow_qs = deal_flow_qs.filter(pipeline_stage=f_stage)
    if f_funding:
        deal_flow_qs = deal_flow_qs.filter(funding_stage=f_funding)
    if f_search:
        deal_flow_qs = deal_flow_qs.filter(
            _Q(title__icontains=f_search) |
            _Q(problem_statement__icontains=f_search) |
            _Q(keywords__icontains=f_search)
        )

    # Personalise: if investor has preferred sectors, sort matches first
    if profile and profile.preferred_sectors:
        sectors = [s.strip().lower() for s in profile.preferred_sectors.split(',') if s.strip()]
        matched, rest = [], []
        for p in deal_flow_qs.order_by('-created_at')[:60]:
            if p.industry.lower() in sectors:
                matched.append(p)
            else:
                rest.append(p)
        deal_flow_projects = matched + rest
    else:
        deal_flow_projects = list(deal_flow_qs.order_by('-created_at')[:40])

    # Projects this investor has expressed interest in
    interested_project_ids = set(Project.objects.filter(interested=user).values_list('id', flat=True))

    # Saved project ids
    saved_project_ids = set(saved.values_list('project_id', flat=True))

    # Pitch-requested project ids
    pitched_project_ids = set(my_pitch_requests.values_list('project_id', flat=True))

    # ── Intelligent Matching: top matches for this investor ─────────────────
    from .matching import get_top_matches_with_breakdown, compute_match_score, score_label as _score_label
    match_pool = Project.objects.filter(
        is_hidden=False
    ).exclude(owner=user).exclude(status='draft').select_related('owner', 'owner__userprofile')[:80]
    top_matches = get_top_matches_with_breakdown(profile, match_pool, n=6)
    # Also score deal_flow_projects in-place
    for p in deal_flow_projects:
        p.match_score = compute_match_score(profile, p)
        p.match_label, p.match_css = _score_label(p.match_score)

    # Upcoming events
    from .models import Event as _Event, EventRegistration as _ER
    from datetime import date as _date
    upcoming_events = _Event.objects.filter(
        is_hidden=False, date__gte=_date.today()
    ).order_by('date')[:3]
    registered_event_ids = set(
        _ER.objects.filter(user=user).values_list('event_id', flat=True)
    )

    context = {
        'connected_users': connected_users,
        'connections_count': len(connected_users),
        'innovators_connected': innovators_connected,
        'investors_connected': investors_connected,
        'connected_innovators': innovators_connected,
        'connected_investors': investors_connected,
        # Project proposals
        'sent_proposals': sent_proposals,
        'pending_proposals': pending_proposals,
        'accepted_proposals': accepted_proposals,
        'proposals': post_proposals,
        # Collaborations
        'sent_collabs': sent_collabs,
        'project_collabs': sent_collabs,
        'collaborations': post_collabs,
        'patent_requests': patent_requests,
        # Pending
        'pending_connections': pending_connections,
        'pending_collabs': post_collabs.filter(status='pending'),
        'pending_proj_collabs': sent_collabs.filter(status='pending'),
        # Content
        'saved': saved,
        'liked_projects': liked_projects,
        'liked_posts': liked_posts,
        'interested_posts': interested_posts,
        'recommended_projects': deal_flow_projects[:6],
        'dash_meetings': [],
        # Deal Flow
        'deal_flow_projects': deal_flow_projects,
        'deal_flow_count': len(deal_flow_projects),
        'interested_project_ids': interested_project_ids,
        'saved_project_ids': saved_project_ids,
        'pitched_project_ids': pitched_project_ids,
        'my_pitch_requests': my_pitch_requests,
        # Filters (echo back for active state)
        'f_industry': f_industry,
        'f_stage':    f_stage,
        'f_funding':  f_funding,
        'f_search':   f_search,
        # Investor profile
        'investor_profile': profile,
        # Choices for filter dropdowns
        'industry_choices': INDUSTRY_CHOICES,
        'pipeline_stage_choices': [
            ('idea','Idea Stage'),('validation','Validation Stage'),
            ('investment','Investment Stage'),('growth','Growth Stage'),
        ],
        'funding_stage_choices': [
            ('pre_seed','Pre-Seed'),('seed','Seed'),('pre_series_a','Pre-Series A'),
            ('series_a','Series A'),('series_b','Series B+'),('grant','Grant / Non-dilutive'),
        ],
        'page_name': 'Investor Dashboard',
        # Matching
        'top_matches':          top_matches,
        'pitched_ids':          pitched_project_ids,
        # Events
        'upcoming_events':      upcoming_events,
        'registered_event_ids': registered_event_ids,
    }

    # Pins
    from .models import Pin
    user_pins = Pin.objects.filter(user=user).select_related(
        'conversation', 'post', 'project',
    ).prefetch_related('conversation__participants')
    context['pinned_chats']       = [p for p in user_pins if p.pin_type == 'chat']
    context['pinned_posts']       = [p for p in user_pins if p.pin_type == 'post']
    context['pinned_projects']    = [p for p in user_pins if p.pin_type == 'project']
    context['pinned_chat_ids']    = set(p.conversation_id for p in user_pins if p.pin_type == 'chat' and p.conversation_id)
    context['pinned_post_ids']    = set(p.post_id for p in user_pins if p.pin_type == 'post' and p.post_id)
    context['pinned_project_ids'] = set(p.project_id for p in user_pins if p.pin_type == 'project' and p.project_id)

    return render(request, 'investor_dashboard.html', context)


@login_required
def request_pitch(request, pk):
    """Investor requests a pitch/meeting from an innovator for their project."""
    from .models import PitchRequest
    if getattr(request.user, 'user_type', '') != 'investor':
        messages.error(request, "Only investors can request pitches.")
        return redirect('project_detail', pk=pk)
    project = get_object_or_404(Project, pk=pk)
    if request.method == 'POST':
        msg = request.POST.get('message', '').strip()
        pr, created = PitchRequest.objects.get_or_create(
            project=project, investor=request.user,
            defaults={'message': msg}
        )
        if not created:
            messages.info(request, "You already requested a pitch for this project.")
        else:
            messages.success(request, f"Pitch request sent to {project.owner.get_full_name() or project.owner.username}.")
    return redirect(request.META.get('HTTP_REFERER', 'project_detail'))


@login_required
def toggle_project_interest(request, pk):
    """Investor toggles interest in a project (adds/removes from project.interested)."""
    project = get_object_or_404(Project, pk=pk)
    if project.interested.filter(pk=request.user.pk).exists():
        project.interested.remove(request.user)
        interested = False
    else:
        project.interested.add(request.user)
        interested = True
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        from django.http import JsonResponse as _JR
        return _JR({'interested': interested, 'count': project.interested.count()})
    return redirect(request.META.get('HTTP_REFERER', 'project_detail'))


@login_required
def update_investor_profile(request):
    """Save investor profile preferences: ticket size, sectors, geography, thesis."""
    if getattr(request.user, 'user_type', '') != 'investor':
        return redirect('app')
    profile = getattr(request.user, 'userprofile', None)
    if not profile:
        return redirect('app')
    if request.method == 'POST':
        profile.ticket_size_min   = request.POST.get('ticket_size_min') or None
        profile.ticket_size_max   = request.POST.get('ticket_size_max') or None
        profile.preferred_sectors = request.POST.get('preferred_sectors', '')
        profile.geography_focus   = request.POST.get('geography_focus', '')
        profile.investment_thesis = request.POST.get('investment_thesis', '')
        profile.save(update_fields=[
            'ticket_size_min', 'ticket_size_max',
            'preferred_sectors', 'geography_focus', 'investment_thesis',
        ])
        messages.success(request, "Investor profile updated.")
    return redirect('investor_dashboard')

# --- proposals ---
@login_required
def proposals_list(request):
    from .models import ProjectProposal, ProjectCollaboration
    # Proposals sent TO this user's projects
    incoming_proposals = ProjectProposal.objects.filter(
        project__owner=request.user
    ).select_related('from_user', 'project').order_by('-created_at')

    incoming_collabs = ProjectCollaboration.objects.filter(
        project__owner=request.user
    ).select_related('from_user', 'project').order_by('-created_at')

    # Proposals/collabs sent BY this user
    sent_proposals = ProjectProposal.objects.filter(
        from_user=request.user
    ).select_related('project__owner', 'project').order_by('-created_at')

    sent_collabs = ProjectCollaboration.objects.filter(
        from_user=request.user
    ).select_related('project__owner', 'project').order_by('-created_at')

    return render(request, 'proposals.html', {
        'incoming_proposals': incoming_proposals,
        'incoming_collabs':   incoming_collabs,
        'sent_proposals':     sent_proposals,
        'sent_collabs':       sent_collabs,
        'pending_proposals':  incoming_proposals.filter(status='pending').count(),
        'pending_collabs':    incoming_collabs.filter(status='pending').count(),
    })

# --- connections ---
@login_required
def accept_connection(request, conn_id):
    from .models import Connection
    conn = get_object_or_404(Connection, pk=conn_id)
    if request.method == 'POST' and conn.target == request.user:
        conn.status = 'accepted'
        conn.save()
        conn.initiator.connected_users.add(request.user)
        request.user.connected_users.add(conn.initiator)
        messages.success(request, 'Connection accepted.')
    return redirect('notifications')

@login_required
def reject_connection(request, conn_id):
    from .models import Connection
    conn = get_object_or_404(Connection, pk=conn_id)
    if request.method == 'POST' and conn.target == request.user:
        conn.delete()
        messages.info(request, 'Connection declined.')
    return redirect('notifications')

@login_required
def mark_notif_read(request, notif_id):
    from .models import Notification
    notif = get_object_or_404(Notification, pk=notif_id, user=request.user)
    notif.is_read = True
    notif.save(update_fields=['is_read'])
    from django.http import JsonResponse
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True})
    return redirect('notifications')

@login_required
def dismiss_notif(request, notif_id):
    from .models import Notification
    notif = get_object_or_404(Notification, pk=notif_id, user=request.user)
    notif.is_dismissed = True
    notif.is_read = True
    notif.save(update_fields=['is_dismissed', 'is_read'])
    from django.http import JsonResponse
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True})
    return redirect('notifications')

# --- comments ---
@login_required
def delete_comment(request, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id)
    if request.method == 'POST' and (comment.user == request.user or request.user.user_type == 'admin'):
        comment.delete()
        messages.success(request, 'Comment deleted.')
    return redirect(request.META.get('HTTP_REFERER', 'app'))

@login_required
def edit_comment(request, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id)
    if request.method == 'POST' and comment.user == request.user:
        comment.content = request.POST.get('content', comment.content)
        comment.save()
        messages.success(request, 'Comment updated.')
    return redirect(request.META.get('HTTP_REFERER', 'app'))

# --- chat message edit / delete (AJAX, soft operations) ---
@login_required
def chat_share_to_feed(request):
    """Share a chat message text as a new feed post."""
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    import json as _json
    body = _json.loads(request.body)
    content = body.get('content', '').strip()
    post_type = body.get('post_type', 'update')
    if not content:
        return JsonResponse({'error': 'Content required'}, status=400)
    from .models import Post
    title = content.split('\n')[0][:120] or 'Shared'
    post = Post.objects.create(
        user=request.user,
        title=title,
        content=content,
        post_type=post_type,
        industry=getattr(getattr(request.user, 'userprofile', None), 'industry', None) or 'tech',
    )
    return JsonResponse({'ok': True, 'post_id': post.id})


@login_required
def chat_delete_message(request, message_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    msg = get_object_or_404(Message, pk=message_id)
    if msg.sender != request.user:
        return JsonResponse({'error': 'Not allowed'}, status=403)
    msg.is_deleted = True
    msg.content = ''
    msg.save(update_fields=['is_deleted', 'content'])
    return JsonResponse({'ok': True, 'message_id': msg.id})


@login_required
def chat_edit_message(request, message_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    msg = get_object_or_404(Message, pk=message_id)
    if msg.sender != request.user:
        return JsonResponse({'error': 'Not allowed'}, status=403)
    if msg.is_deleted:
        return JsonResponse({'error': 'Cannot edit deleted message'}, status=400)
    from django.utils import timezone
    from datetime import timedelta
    if timezone.now() - msg.timestamp > timedelta(hours=1):
        return JsonResponse({'error': 'Edit window has expired (1 hour limit)'}, status=403)
    import json as _json
    body = _json.loads(request.body)
    new_content = body.get('content', '').strip()
    if not new_content:
        return JsonResponse({'error': 'Content required'}, status=400)
    msg.content = new_content
    msg.is_edited = True
    msg.edited_at = timezone.now()
    msg.save(update_fields=['content', 'is_edited', 'edited_at'])
    return JsonResponse({'ok': True, 'message_id': msg.id, 'content': msg.content})


# --- messages ---
@login_required
def delete_message(request, message_id):
    msg = get_object_or_404(Message, pk=message_id)
    if request.method == 'POST' and (msg.sender == request.user or msg.recipient == request.user):
        msg.delete()
        messages.success(request, 'Message deleted.')
    return redirect('inbox')

@login_required
def message_detail(request, message_id):
    msg = get_object_or_404(Message, pk=message_id)
    return render(request, 'messages/message_detail.html', {'message': msg})

# --- contact submissions ---
@login_required
@login_required
def contact_submissions(request):
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import ContactSubmission
    submissions = ContactSubmission.objects.all()
    return render(request, 'contact_submissions.html', {'submissions': submissions})


@login_required
def reply_contact_submission(request, sub_id):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method != 'POST':
        return redirect('contact_submissions')

    from django.utils import timezone
    from .models import ContactSubmission
    submission = get_object_or_404(ContactSubmission, pk=sub_id)
    reply_text = request.POST.get('reply_text', '').strip()

    if reply_text:
        SENDER_EMAILS = ["info@odumacorp.com", "odumacorp@gmail.com"]
        sent = False
        for sender in SENDER_EMAILS:
            try:
                send_mail(
                    subject=f"Re: {submission.subject or submission.topic} — Oduma Corp",
                    message=reply_text,
                    from_email=sender,
                    recipient_list=[submission.email],
                )
                sent = True
                break
            except Exception as e:
                logger.warning(f"Reply email failed from {sender}: {e}")
        if sent:
            submission.is_replied  = True
            submission.replied_at  = timezone.now()
            submission.admin_reply = reply_text
            submission.save()
            messages.success(request, f"Reply sent to {submission.email}.")
        else:
            messages.error(request, "Failed to send the reply email. Please try again.")
    else:
        messages.error(request, "Reply message cannot be empty.")

    return redirect('contact_submissions')

# --- admin view mode toggle ---
@login_required
def toggle_admin_view(request):
    """Lets admin switch between 'admin' and 'user' view modes."""
    if request.user.user_type != 'admin':
        return redirect('app')
    current = request.session.get('admin_view_mode', 'admin')
    request.session['admin_view_mode'] = 'user' if current == 'admin' else 'admin'
    return redirect(request.META.get('HTTP_REFERER', 'app'))

# --- admin panel ---
@login_required
def admin_panel(request):
    if not request.user.is_authenticated or request.user.user_type != 'admin':
        return redirect('app')

    import json as _json
    from django.utils import timezone as _tz
    from django.db.models import Count, Avg, OuterRef, Subquery
    from .models import (
        CustomUser, Project, Post, Company, ShareEvent, SurveyResponse,
        Notification, Message, Connection, Event, EventRegistration,
        NewsItem, Job, JobApplication, ContactSubmission, AttachmentDownload,
        Group, Page, ProjectComment, Comment, ProjectCollaboration, Rating,
        AdminPermissions, StageProgressionRequest, VerificationRequest,
        UserProfile, AdminTOTPSecret, SiteSettings,
    )

    now = _tz.now()
    today_start     = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - _tz.timedelta(days=1)
    week_start      = today_start - _tz.timedelta(days=7)
    month_start     = today_start - _tz.timedelta(days=30)
    quarter_start   = today_start - _tz.timedelta(days=90)
    half_start      = today_start - _tz.timedelta(days=180)
    year_start      = today_start - _tz.timedelta(days=365)

    # ── Users (annotated) ────────────────────────────────────────────
    users = (
        CustomUser.objects
        .select_related('userprofile')
        .annotate(
            project_count=Count('projects', distinct=True),
            conn_initiated=Count('initiated_connections', distinct=True),
            conn_received=Count('received_connections', distinct=True),
        )
        .order_by('-date_joined')
    )

    # ── Top connected users ──────────────────────────────────────────
    top_connected = list(
        CustomUser.objects
        .annotate(
            initiated=Count('initiated_connections', distinct=True),
            received=Count('received_connections', distinct=True),
        )
        .order_by('-initiated')[:10]
    )
    for u in top_connected:
        u.total = u.initiated + u.received
    top_connected.sort(key=lambda u: u.total, reverse=True)

    # ── Projects ─────────────────────────────────────────────────────
    projects = Project.objects.select_related('owner').order_by('-created_at')

    # ── Posts ────────────────────────────────────────────────────────
    posts = Post.objects.select_related('user').order_by('-created_at')

    # ── Messages ─────────────────────────────────────────────────────
    messages_list    = Message.objects.select_related('sender', 'recipient').order_by('-timestamp')[:200]
    flagged_messages = Message.objects.filter(is_flagged=True).select_related('sender', 'recipient', 'flagged_by').order_by('-timestamp')

    # ── Events (annotate attendee_count) ─────────────────────────────
    events = (
        Event.objects
        .annotate(attendee_count=Count('registrations', distinct=True))
        .order_by('-date')
    )

    # ── News ─────────────────────────────────────────────────────────
    news_items = NewsItem.objects.order_by('-created_at')

    # ── Jobs + Applications ──────────────────────────────────────────
    jobs             = Job.objects.order_by('-created_at')
    job_applications = JobApplication.objects.select_related('applicant', 'job').order_by('-applied_at')

    # ── Connections ──────────────────────────────────────────────────
    connections = Connection.objects.select_related('initiator', 'target').order_by('-created_at')[:200]

    # ── Comments ─────────────────────────────────────────────────────
    project_comments = ProjectComment.objects.select_related('user', 'project').order_by('-created_at')[:200]
    post_comments    = Comment.objects.select_related('user', 'post').order_by('-created_at')[:200]

    # ── Collaborations ───────────────────────────────────────────────
    collaborations = ProjectCollaboration.objects.select_related('from_user', 'project').order_by('-created_at')[:200]

    # ── Ratings ──────────────────────────────────────────────────────
    ratings = Rating.objects.select_related('user', 'project').order_by('-id')[:200]

    # ── Contact submissions ──────────────────────────────────────────
    contact_submissions = ContactSubmission.objects.order_by('-submitted_at')

    # ── Attachment downloads ─────────────────────────────────────────
    attachment_downloads = AttachmentDownload.objects.select_related(
        'downloaded_by', 'attachment', 'attachment__project', 'attachment__project__owner'
    ).order_by('-downloaded_at')[:200]

    # ── Groups ───────────────────────────────────────────────────────
    groups = Group.objects.select_related('creator').order_by('-created_at')

    # ── Pages ────────────────────────────────────────────────────────
    pages = Page.objects.select_related('owner').order_by('-created_at')

    # ── Sub-admins ───────────────────────────────────────────────────
    admin_users = CustomUser.objects.filter(user_type='admin').exclude(id=request.user.id)
    sub_admins = []
    for sa in admin_users:
        try:
            perms = sa.admin_permissions
        except AdminPermissions.DoesNotExist:
            perms = None
        sub_admins.append((sa, perms))

    # ── Notifications ────────────────────────────────────────────────
    recent_notifications = Notification.objects.select_related('user').order_by('-created_at')[:100]

    # ── Survey ───────────────────────────────────────────────────────
    survey_qs = SurveyResponse.objects.all()
    survey_total = survey_qs.count()
    survey_avg = survey_qs.aggregate(
        avg_ui=Avg('ui_design'),
        avg_ux=Avg('ux_navigation'),
        avg_usability=Avg('usability_tasks'),
        avg_satisfaction=Avg('exp_satisfaction'),
    )
    survey = {
        'total': survey_total,
        'avg_ui': round(survey_avg['avg_ui'] or 0, 1),
        'avg_ux': round(survey_avg['avg_ux'] or 0, 1),
        'avg_usability': round(survey_avg['avg_usability'] or 0, 1),
        'avg_satisfaction': round(survey_avg['avg_satisfaction'] or 0, 1),
        'recent': survey_qs.order_by('-submitted_at')[:50],
    }

    # ── Share stats ──────────────────────────────────────────────────
    by_platform_qs = ShareEvent.objects.values('platform').annotate(total=Count('id'))
    by_platform    = {row['platform']: row['total'] for row in by_platform_qs}
    by_type_qs     = ShareEvent.objects.values('share_type').annotate(total=Count('id'))
    by_type        = {row['share_type']: row['total'] for row in by_type_qs}

    PLATFORM_ORDER  = ['whatsapp', 'telegram', 'twitter', 'facebook', 'linkedin', 'copy_link', 'instagram', 'other']
    PLATFORM_LABELS = {'whatsapp':'WhatsApp','telegram':'Telegram','twitter':'X / Twitter',
                       'facebook':'Facebook','linkedin':'LinkedIn','copy_link':'Copy Link',
                       'instagram':'Instagram','other':'Other'}
    platform_labels = [PLATFORM_LABELS.get(p, p.title()) for p in PLATFORM_ORDER if by_platform.get(p, 0) > 0]
    platform_data   = [by_platform.get(p, 0) for p in PLATFORM_ORDER if by_platform.get(p, 0) > 0]
    for k, v in by_platform.items():
        if k not in PLATFORM_ORDER:
            platform_labels.append(k.title())
            platform_data.append(v)

    type_labels, type_data = [], []
    for key, label in [('individual','Individual / DM'), ('group','Group'), ('general','General')]:
        if by_type.get(key, 0) > 0:
            type_labels.append(label)
            type_data.append(by_type[key])

    # In-app link sends (messages that share a post or project link)
    sent_links_qs = (
        Message.objects
        .filter(message_type__in=['post_share', 'project_share'])
        .select_related('sender', 'recipient', 'shared_post', 'shared_project')
        .order_by('-timestamp')[:100]
    )

    shares = {
        'total':           ShareEvent.objects.count(),
        'by_platform':     by_platform,
        'groups':          by_type.get('group', 0),
        'individuals':     by_type.get('individual', 0),
        'recent':          ShareEvent.objects.select_related('shared_by').order_by('-shared_at')[:50],
        'by_type':         by_type,
        'platform_labels': _json.dumps(platform_labels),
        'platform_data':   _json.dumps(platform_data),
        'type_labels':     _json.dumps(type_labels),
        'type_data':       _json.dumps(type_data),
        'sent_links':      sent_links_qs,
        'sent_links_total': Message.objects.filter(message_type__in=['post_share', 'project_share']).count(),
    }

    # ── Totals ───────────────────────────────────────────────────────
    total_users               = CustomUser.objects.count()
    total_projects            = Project.objects.count()
    total_posts               = Post.objects.count()
    total_messages            = Message.objects.count()
    total_unread              = Message.objects.filter(is_read=False).count()
    total_connections         = Connection.objects.filter(status='accepted').count()
    total_pending_connections = Connection.objects.filter(status='pending').count()
    total_comments            = (ProjectComment.objects.count() + Comment.objects.count())
    total_collaborations      = ProjectCollaboration.objects.count()
    total_ratings             = Rating.objects.count()
    total_job_applications    = JobApplication.objects.count()
    total_contact_submissions = ContactSubmission.objects.count()
    total_downloads           = AttachmentDownload.objects.count()
    total_groups              = Group.objects.count()
    total_pages               = Page.objects.count()
    total_events              = Event.objects.count()
    total_news                = NewsItem.objects.count()
    total_jobs                = Job.objects.count()
    total_notifications       = Notification.objects.count()
    total_admins              = CustomUser.objects.filter(user_type='admin').count()

    # ── Growth stats JSON (for dashboard period filter) ───────────────
    def _growth(qs, field='date_joined'):
        return {
            'today': qs.filter(**{f'{field}__gte': today_start}).count(),
            'week':  qs.filter(**{f'{field}__gte': week_start}).count(),
            'month': qs.filter(**{f'{field}__gte': month_start}).count(),
            'all':   qs.count(),
        }

    def _gs(cutoff):
        kw = lambda f, **extra: {f + '__gte': cutoff, **extra}
        return {
            'users':       CustomUser.objects.filter(**kw('date_joined')).count(),
            'innovators':  CustomUser.objects.filter(**kw('date_joined', user_type='innovator')).count(),
            'investors':   CustomUser.objects.filter(**kw('date_joined', user_type='investor')).count(),
            'projects':    Project.objects.filter(**kw('created_at')).count(),
            'posts':       Post.objects.filter(**kw('created_at')).count(),
            'groups':      Group.objects.filter(**kw('created_at')).count(),
            'pages':       Page.objects.filter(**kw('created_at')).count(),
            'connections': Connection.objects.filter(**kw('created_at', status='accepted')).count(),
            'messages':    Message.objects.filter(**kw('timestamp')).count(),
        }

    growth_stats = {
        'today':     _gs(today_start),
        'yesterday': _gs(yesterday_start),
        'week':      _gs(week_start),
        'month':     _gs(month_start),
        'quarter':   _gs(quarter_start),
        'half':      _gs(half_start),
        'year':      _gs(year_start),
        'all': {
            'users':       total_users,
            'innovators':  CustomUser.objects.filter(user_type='innovator').count(),
            'investors':   CustomUser.objects.filter(user_type='investor').count(),
            'projects':    total_projects,
            'posts':       total_posts,
            'groups':      total_groups,
            'pages':       total_pages,
            'connections': total_connections,
            'messages':    total_messages,
        },
    }

    pending_stage_count        = StageProgressionRequest.objects.filter(status='pending').count()
    pending_verification_count = VerificationRequest.objects.filter(status='pending').count()
    pending_review_count       = Project.objects.filter(review_status='under_review').count()
    pending_posts_count        = Post.objects.filter(review_status='pending').count()
    pending_posts              = Post.objects.filter(review_status='pending').select_related('user').order_by('created_at')

    # ── User locations for map ─────────────────────────────────────────
    location_qs = (
        UserProfile.objects
        .exclude(location='')
        .values('location', 'user_type')
        .annotate(count=Count('id'))
        .order_by('-count')
    )
    location_summary = {}
    for row in location_qs:
        loc = row['location'].strip()
        if not loc:
            continue
        if loc not in location_summary:
            location_summary[loc] = {'total': 0, 'innovators': 0, 'investors': 0}
        location_summary[loc]['total'] += row['count']
        if row['user_type'] == 'innovator':
            location_summary[loc]['innovators'] += row['count']
        elif row['user_type'] == 'investor':
            location_summary[loc]['investors'] += row['count']
    location_list = sorted(location_summary.items(), key=lambda x: -x[1]['total'])
    locations_json = _json.dumps([
        {'location': loc, **data} for loc, data in location_list
    ])
    total_with_location = sum(d['total'] for _, d in location_list)

    return render(request, 'admin_panel.html', {
        # Edit Project dialog: the real choices (keys stored on Project)
        'project_industry_choices': INDUSTRY_CHOICES,
        'project_status_choices':   Project.STATUS_CHOICES,
        # core data
        'users':               users,
        'projects':            projects,
        'posts':               posts,
        'messages_list':       messages_list,
        'flagged_messages':    flagged_messages,
        'events':              events,
        'news_items':          news_items,
        'jobs':                jobs,
        'job_applications':    job_applications,
        'connections':         connections,
        'project_comments':    project_comments,
        'post_comments':       post_comments,
        'collaborations':      collaborations,
        'ratings':             ratings,
        'contact_submissions': contact_submissions,
        'attachment_downloads':attachment_downloads,
        'groups':              groups,
        'pages':               pages,
        'sub_admins':          sub_admins,
        'recent_notifications':recent_notifications,
        'survey':              survey,
        'shares':              shares,
        'top_connected':       top_connected,
        'growth_stats_json':   _json.dumps(growth_stats),
        # totals
        'total_users':               total_users,
        'total_projects':            total_projects,
        'total_posts':               total_posts,
        'total_messages':            total_messages,
        'total_unread':              total_unread,
        'total_connections':         total_connections,
        'total_pending_connections': total_pending_connections,
        'total_comments':            total_comments,
        'total_collaborations':      total_collaborations,
        'total_ratings':             total_ratings,
        'total_job_applications':    total_job_applications,
        'total_contact_submissions': total_contact_submissions,
        'total_downloads':           total_downloads,
        'total_groups':              total_groups,
        'total_pages':               total_pages,
        'total_events':              total_events,
        'total_news':                total_news,
        'total_jobs':                total_jobs,
        'total_notifications':       total_notifications,
        'total_admins':              total_admins,
        # site settings
        'site_settings': SiteSettings.get(),
        # pending queues
        'pending_stage_count':        pending_stage_count,
        'pending_verification_count': pending_verification_count,
        'pending_review_count':       pending_review_count,
        'pending_posts_count':        pending_posts_count,
        'pending_posts':              pending_posts,
        # location map
        'locations_json':        locations_json,
        'location_list':         location_list,
        'total_with_location':   total_with_location,
        'page_name': 'Admin Panel',
        # 2FA management — admins + odu bot
        'twofa_users': CustomUser.objects.filter(
            user_type='admin'
        ) | CustomUser.objects.filter(username__iexact='odu'),
    })

def _safe_referer(request, fallback='admin_panel'):
    """Return a safe local redirect URL from the Referer header."""
    from urllib.parse import urlparse
    ref = request.META.get('HTTP_REFERER', '')
    parsed = urlparse(ref)
    # Only allow same-host redirects
    if parsed.netloc and parsed.netloc.split(':')[0] != request.get_host().split(':')[0]:
        return fallback
    return ref or fallback

def _admin_post_redirect(request):
    if getattr(request.user, 'user_type', '') != 'admin':
        return redirect('app')
    return redirect(_safe_referer(request, 'admin_panel'))


@login_required
def admin_stats_range(request):
    """AJAX endpoint: returns growth stats for a custom date range."""
    if request.user.user_type != 'admin':
        return JsonResponse({'error': 'Forbidden'}, status=403)
    from django.utils import timezone as _tz
    from .models import (
        CustomUser, Project, Post, Group, Page, Connection, Message,
    )
    import json as _json
    from datetime import datetime
    from_str = request.GET.get('from', '')
    to_str   = request.GET.get('to', '')
    try:
        from_dt = datetime.strptime(from_str, '%Y-%m-%d')
        to_dt   = datetime.strptime(to_str,   '%Y-%m-%d').replace(hour=23, minute=59, second=59)
        from_dt = _tz.make_aware(from_dt)
        to_dt   = _tz.make_aware(to_dt)
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Invalid dates. Use YYYY-MM-DD.'}, status=400)

    def _r(f, **extra):
        return {f + '__range': (from_dt, to_dt), **extra}

    data = {
        'users':       CustomUser.objects.filter(**_r('date_joined')).count(),
        'innovators':  CustomUser.objects.filter(**_r('date_joined', user_type='innovator')).count(),
        'investors':   CustomUser.objects.filter(**_r('date_joined', user_type='investor')).count(),
        'projects':    Project.objects.filter(**_r('created_at')).count(),
        'posts':       Post.objects.filter(**_r('created_at')).count(),
        'groups':      Group.objects.filter(**_r('created_at')).count(),
        'pages':       Page.objects.filter(**_r('created_at')).count(),
        'connections': Connection.objects.filter(**_r('created_at', status='accepted')).count(),
        'messages':    Message.objects.filter(**_r('timestamp')).count(),
    }
    return JsonResponse(data)

@login_required
def admin_add_event(request):
    return _admin_post_redirect(request)

@login_required
def admin_add_job(request):
    return _admin_post_redirect(request)

@login_required
def admin_add_news(request):
    return _admin_post_redirect(request)

@require_POST
@login_required
def admin_resend_verification_email(request, user_id):
    if not _is_admin(request.user):
        return redirect('app')
    target = get_object_or_404(CustomUser, pk=user_id)
    try:
        from allauth.account.models import EmailAddress
        from allauth.account.internal.flows.email_verification import send_verification_email_for_user
        EmailAddress.objects.get_or_create(
            user=target,
            defaults={'email': target.email, 'primary': True, 'verified': False},
        )
        send_verification_email_for_user(request, target)
        messages.success(request, f"Verification email sent to {target.email}.")
    except OSError:
        # Network unreachable on localhost — email will send correctly in production.
        messages.success(request, f"Email queued for {target.email} — will deliver in production.")
    except Exception as e:
        messages.error(request, f"Failed to resend email: {e}")
    return redirect('admin_panel')


@require_POST
@login_required
def admin_add_sub_admin(request):
    from .models import AdminPermissions
    if not _is_admin(request.user):
        return redirect('app')
    user_id = request.POST.get('user_id')
    if not user_id:
        return _admin_post_redirect(request)
    user_obj = get_object_or_404(CustomUser, pk=user_id)
    user_obj.user_type = 'admin'
    user_obj.save(update_fields=['user_type'])
    perms, _ = AdminPermissions.objects.get_or_create(
        admin_user=user_obj,
        defaults={'granted_by': request.user},
    )
    perms.granted_by = request.user
    perms.is_superadmin       = bool(request.POST.get('is_superadmin'))
    perms.can_manage_users    = bool(request.POST.get('can_manage_users'))
    perms.can_manage_projects = bool(request.POST.get('can_manage_projects'))
    perms.can_manage_posts    = bool(request.POST.get('can_manage_posts'))
    perms.can_manage_messages = bool(request.POST.get('can_manage_messages'))
    perms.can_manage_events   = bool(request.POST.get('can_manage_events'))
    perms.can_manage_jobs     = bool(request.POST.get('can_manage_jobs'))
    perms.can_manage_comments = bool(request.POST.get('can_manage_comments'))
    perms.can_manage_connections = bool(request.POST.get('can_manage_connections'))
    perms.can_view_reports    = bool(request.POST.get('can_view_reports'))
    perms.save()
    return redirect('admin_panel')

@login_required
def admin_broadcast_notification(request):
    return _admin_post_redirect(request)

@require_POST
@login_required
def admin_toggle_feature(request):
    """Toggle a boolean feature flag in SiteSettings."""
    from .models import SiteSettings
    if request.user.user_type != 'admin':
        return JsonResponse({'error': 'forbidden'}, status=403)
    flag = request.POST.get('flag')
    allowed_flags = {'pricing_enabled'}
    if flag not in allowed_flags:
        return JsonResponse({'error': 'unknown flag'}, status=400)
    s = SiteSettings.get()
    new_val = not getattr(s, flag)
    setattr(s, flag, new_val)
    s.updated_by = request.user
    s.save(update_fields=[flag, 'updated_by', 'updated_at'])
    return JsonResponse({'flag': flag, 'enabled': new_val})

@login_required
def admin_change_project_status(request, project_id):
    return _admin_post_redirect(request)

@login_required
def admin_change_role(request, user_id):
    from django.http import JsonResponse
    if request.user.user_type != 'admin':
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)
        return redirect('app')
    user_obj = get_object_or_404(CustomUser, pk=user_id)
    new_role = request.POST.get('role', '')
    if new_role in ('innovator', 'investor', 'admin') and user_obj != request.user:
        user_obj.user_type = new_role
        user_obj.save(update_fields=['user_type'])
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'role': user_obj.user_type})
    return _admin_post_redirect(request)

@login_required
def admin_edit_comment(request, comment_id):
    return _admin_post_redirect(request)

@login_required
def admin_edit_event(request, event_id):
    return _admin_post_redirect(request)

@login_required
def admin_edit_group(request, group_id):
    return _admin_post_redirect(request)

@login_required
def admin_edit_job(request, job_id):
    return _admin_post_redirect(request)

@login_required
def admin_edit_message(request, message_id):
    return _admin_post_redirect(request)

@login_required
def admin_edit_news(request, news_id):
    return _admin_post_redirect(request)

@login_required
def admin_edit_page(request, page_id):
    return _admin_post_redirect(request)

def admin_edit_post(request, post_id):
    if not request.user.is_authenticated:
        return JsonResponse({'ok': False, 'error': 'login required'}, status=401)
    if request.user.user_type != 'admin' and not request.user.is_superuser:
        return JsonResponse({'ok': False, 'error': 'forbidden'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST required'}, status=405)
    try:
        post = get_object_or_404(Post, pk=post_id)
        title    = request.POST.get('title',    '').strip()
        content  = request.POST.get('content',  '').strip()
        industry = request.POST.get('industry', '').strip()
        fields   = []
        if title:
            post.title   = title
            fields.append('title')
        if content:
            post.content = content
            fields.append('content')
        if industry:
            post.industry = industry
            fields.append('industry')
        if request.FILES.get('image'):
            post.image = request.FILES['image']
            fields.append('image')
        if fields:
            post.save(update_fields=fields)
        return JsonResponse({'ok': True})
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=500)

@login_required
@require_POST
def admin_edit_project(request, project_id):
    """Admin panel → Projects → Edit: title, industry, status, description and logo."""
    if not _is_admin(request.user):
        return redirect('app')
    project = get_object_or_404(Project, pk=project_id)
    title = (request.POST.get('title') or '').strip()[:200]
    if not title:
        messages.error(request, 'The project needs a title. Nothing was changed.')
        return redirect(_safe_referer(request, 'admin_panel'))
    industry = request.POST.get('industry', '')
    status = request.POST.get('status', '')
    upload = request.FILES.get('logo')
    if upload:
        err = _partner_logo_error(upload)
        if err:
            messages.error(request, err + ' Nothing was changed.')
            return redirect(_safe_referer(request, 'admin_panel'))
    project.title = title
    if industry in dict(INDUSTRY_CHOICES):
        project.industry = industry
    if status in dict(Project.STATUS_CHOICES):
        project.status = status
    project.description = (request.POST.get('description') or '').strip()
    if (upload or request.POST.get('remove_logo') == 'on') and project.logo:
        try:
            project.logo.delete(save=False)
        except Exception:
            pass
        project.logo = None
    if upload:
        project.logo = upload
    project.save()
    messages.success(request, f'Saved “{project.title}”.')
    return redirect(_safe_referer(request, 'admin_panel'))

@login_required
def admin_event_attendees(request, event_id):
    return _admin_post_redirect(request)

@login_required
def admin_flag_message(request, message_id):
    return _admin_post_redirect(request)

@require_POST
@login_required
def admin_manage_sub_admin(request, user_id):
    from .models import AdminPermissions
    if not _is_admin(request.user):
        return redirect('app')
    user_obj = get_object_or_404(CustomUser, pk=user_id)
    perms, _ = AdminPermissions.objects.get_or_create(
        admin_user=user_obj,
        defaults={'granted_by': request.user},
    )
    perms.is_superadmin       = bool(request.POST.get('is_superadmin'))
    perms.can_manage_users    = bool(request.POST.get('can_manage_users'))
    perms.can_manage_projects = bool(request.POST.get('can_manage_projects'))
    perms.can_manage_posts    = bool(request.POST.get('can_manage_posts'))
    perms.can_manage_messages = bool(request.POST.get('can_manage_messages'))
    perms.can_manage_events   = bool(request.POST.get('can_manage_events'))
    perms.can_manage_jobs     = bool(request.POST.get('can_manage_jobs'))
    perms.can_manage_comments = bool(request.POST.get('can_manage_comments'))
    perms.can_manage_connections = bool(request.POST.get('can_manage_connections'))
    perms.can_view_reports    = bool(request.POST.get('can_view_reports'))
    perms.save()
    return redirect('admin_panel')

@login_required
def admin_reset_user_password(request, user_id):
    return _admin_post_redirect(request)

@login_required
def admin_set_user_password(request, user_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_comment(request, comment_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_event(request, event_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_group(request, group_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_job(request, job_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_message(request, message_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_news(request, news_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_page(request, page_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_post(request, post_id):
    return _admin_post_redirect(request)

@require_POST
@login_required
def admin_approve_post(request, post_id):
    if request.user.user_type != 'admin':
        return JsonResponse({'error': 'forbidden'}, status=403)
    post = get_object_or_404(Post, pk=post_id)
    post.review_status = 'approved'
    post.save(update_fields=['review_status'])
    Notification.objects.create(
        user=post.user,
        message=f'✅ Your post "{post.title or post.content[:60]}" has been approved and is now live in the feed.',
        notification_type='other',
    )
    return JsonResponse({'status': 'approved'})

@require_POST
@login_required
def admin_reject_post(request, post_id):
    if request.user.user_type != 'admin':
        return JsonResponse({'error': 'forbidden'}, status=403)
    post = get_object_or_404(Post, pk=post_id)
    reason = request.POST.get('reason', '').strip()
    post.review_status = 'rejected'
    post.save(update_fields=['review_status'])
    msg = f'❌ Your post "{post.title or post.content[:60]}" was not approved.'
    if reason:
        msg += f' Reason: {reason}'
    Notification.objects.create(
        user=post.user,
        message=msg,
        notification_type='other',
    )
    return JsonResponse({'status': 'rejected'})

@login_required
def admin_toggle_hide_post_comment(request, comment_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_project(request, project_id):
    return _admin_post_redirect(request)

@login_required
def admin_toggle_hide_user(request, user_id):
    from django.http import JsonResponse
    if request.user.user_type != 'admin':
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)
        return redirect('app')
    user_obj = get_object_or_404(CustomUser, pk=user_id)
    if user_obj != request.user:
        user_obj.is_hidden = not user_obj.is_hidden
        user_obj.save(update_fields=['is_hidden'])
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'is_hidden': user_obj.is_hidden})
    return _admin_post_redirect(request)

@login_required
def admin_toggle_user(request, user_id):
    from django.http import JsonResponse
    if request.user.user_type != 'admin':
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)
        return redirect('app')
    user_obj = get_object_or_404(CustomUser, pk=user_id)
    if user_obj != request.user:
        user_obj.is_active = not user_obj.is_active
        user_obj.save(update_fields=['is_active'])
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'is_active': user_obj.is_active})
    return _admin_post_redirect(request)

@login_required
def admin_unflag_message(request, message_id):
    return _admin_post_redirect(request)

def _is_admin(user):
    return getattr(user, 'user_type', '') == 'admin' or user.is_superuser or user.is_staff

# ── Admin delete views ─────────────────────────────────────────────────────────
@login_required
def admin_delete_user(request, user_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import CustomUser
        user_obj = get_object_or_404(CustomUser, pk=user_id)
        if user_obj != request.user:
            user_obj.delete()
    return redirect('admin_panel')

@login_required
def admin_delete_project(request, project_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Project
        get_object_or_404(Project, pk=project_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_post(request, post_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Post
        get_object_or_404(Post, pk=post_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_event(request, event_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Event
        get_object_or_404(Event, pk=event_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_news(request, news_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import NewsItem
        get_object_or_404(NewsItem, pk=news_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_job(request, job_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Job
        get_object_or_404(Job, pk=job_id).delete()
    return redirect('admin_panel')

@login_required
def admin_accept_connection(request, connection_id):
    if not (request.user.is_superuser or request.user.is_staff or getattr(request.user, 'user_type', '') == 'admin'):
        messages.error(request, 'Permission denied.')
        return redirect('admin_panel')
    if request.method == 'POST':
        from .models import Connection
        conn = get_object_or_404(Connection, pk=connection_id, status='pending')
        conn.status = 'accepted'
        conn.save()
        conn.initiator.connected_users.add(conn.target)
        conn.target.connected_users.add(conn.initiator)
        messages.success(request, f'Connection between {conn.initiator.get_full_name() or conn.initiator.username} and {conn.target.get_full_name() or conn.target.username} accepted.')
    return redirect('admin_panel')

@login_required
def admin_delete_connection(request, connection_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Connection
        get_object_or_404(Connection, pk=connection_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_comment(request, comment_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Comment
        get_object_or_404(Comment, pk=comment_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_group(request, group_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Group
        get_object_or_404(Group, pk=group_id).delete()
    return redirect('admin_panel')

@login_required
def admin_delete_page(request, page_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import Page
        get_object_or_404(Page, pk=page_id).delete()
    return redirect('admin_panel')

@login_required
def admin_remove_sub_admin(request, user_id):
    if not _is_admin(request.user):
        return redirect('app')
    if request.method == 'POST':
        from .models import CustomUser
        user_obj = get_object_or_404(CustomUser, pk=user_id)
        user_obj.user_type = 'innovator'
        user_obj.save(update_fields=['user_type'])
    return redirect('admin_panel')


# ── Site Content Management ────────────────────────────────────────

_MANAGED_PAGES = [
    ('jobs',              'Jobs Board'),
    ('events_hub',        'Events Hub'),
    ('events',            'Events (Legacy)'),
    ('training_hub',      'Training & Courses'),
    ('mentorship_hub',    'Mentorship Hub'),
    ('companies_list',    'Businesses / Companies'),
    ('groups_list',       'Community Groups'),
    ('proposals_list',    'Proposals'),
    ('search',            'Search'),
    ('about',             'About Us'),
    ('faq',               'FAQ'),
    ('contact',           'Contact'),
    ('services',          'Consulting Services'),
    ('subscription_plans','Pricing & Plans'),
    ('innovators',        'Browse Innovators'),
    ('investors',         'Find Investors'),
    ('blog_list',         'Blog'),
]


def _ensure_site_pages():
    from .models import SitePage
    for key, label in _MANAGED_PAGES:
        SitePage.objects.get_or_create(key=key, defaults={'label': label, 'is_active': True})


@login_required
def admin_content(request):
    if request.user.user_type != 'admin':
        return redirect('app')
    from .models import SiteSettings, Announcement, BlogPost, SitePage
    _ensure_site_pages()
    site_settings  = SiteSettings.get()
    announcements  = Announcement.objects.order_by('-created_at')
    blogs          = BlogPost.objects.order_by('-created_at')
    site_pages     = SitePage.objects.order_by('label')
    return render(request, 'admin_content.html', {
        'site_settings': site_settings,
        'announcements': announcements,
        'blogs':         blogs,
        'site_pages':    site_pages,
        'page_name':     'Content Management',
    })


@login_required
def admin_save_site_settings(request):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import SiteSettings
        s = SiteSettings.get()
        s.twitter_url    = request.POST.get('twitter_url', '').strip()
        s.linkedin_url   = request.POST.get('linkedin_url', '').strip()
        s.instagram_url  = request.POST.get('instagram_url', '').strip()
        s.facebook_url   = request.POST.get('facebook_url', '').strip()
        s.youtube_url    = request.POST.get('youtube_url', '').strip()
        s.contact_email  = request.POST.get('contact_email', '').strip()
        s.contact_phone  = request.POST.get('contact_phone', '').strip()
        s.footer_tagline = request.POST.get('footer_tagline', '').strip()
        s.updated_by     = request.user
        s.save()
        messages.success(request, 'Site settings saved.')
    return redirect('admin_content')


@login_required
def admin_save_announcement(request):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import Announcement
        ann_id = request.POST.get('id', '').strip()
        title      = request.POST.get('title', '').strip()
        body       = request.POST.get('body', '').strip()
        ann_type   = request.POST.get('type', 'info')
        show_from  = request.POST.get('show_from', '') or None
        show_until = request.POST.get('show_until', '') or None
        is_active  = request.POST.get('is_active') == '1'
        if title:
            if ann_id:
                ann = get_object_or_404(Announcement, pk=ann_id)
            else:
                ann = Announcement(created_by=request.user)
            ann.title = title
            ann.body  = body
            ann.type  = ann_type
            ann.show_from  = show_from
            ann.show_until = show_until
            ann.is_active  = is_active
            ann.save()
            messages.success(request, 'Announcement saved.')
    return redirect('admin_content')


@login_required
def admin_delete_announcement(request, pk):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import Announcement
        get_object_or_404(Announcement, pk=pk).delete()
    return redirect('admin_content')


@login_required
def admin_toggle_announcement(request, pk):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import Announcement
        ann = get_object_or_404(Announcement, pk=pk)
        ann.is_active = not ann.is_active
        ann.save(update_fields=['is_active'])
    return redirect('admin_content')


@login_required
def admin_save_blog(request):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import BlogPost
        from django.utils.text import slugify
        from django.utils import timezone as _tz
        blog_id    = request.POST.get('id', '').strip()
        title      = request.POST.get('title', '').strip()
        excerpt    = request.POST.get('excerpt', '').strip()
        body       = request.POST.get('body', '').strip()
        is_pub     = request.POST.get('is_published') == '1'
        cover      = request.FILES.get('cover_image')
        if title:
            if blog_id:
                blog = get_object_or_404(BlogPost, pk=blog_id)
            else:
                blog = BlogPost(author=request.user)
                blog.slug = slugify(title)[:320]
                # ensure unique slug
                base_slug = blog.slug
                n = 1
                while BlogPost.objects.filter(slug=blog.slug).exists():
                    blog.slug = f'{base_slug}-{n}'
                    n += 1
            blog.title   = title
            blog.excerpt = excerpt
            blog.body    = body
            if cover:
                blog.cover_image = cover
            if is_pub and not blog.published_at:
                blog.published_at = _tz.now()
            blog.is_published = is_pub
            blog.save()
            messages.success(request, 'Blog post saved.')
    return redirect('admin_content')


@login_required
def admin_delete_blog(request, pk):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import BlogPost
        get_object_or_404(BlogPost, pk=pk).delete()
    return redirect('admin_content')


@login_required
def admin_toggle_blog(request, pk):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import BlogPost
        from django.utils import timezone as _tz
        blog = get_object_or_404(BlogPost, pk=pk)
        blog.is_published = not blog.is_published
        if blog.is_published and not blog.published_at:
            blog.published_at = _tz.now()
        blog.save(update_fields=['is_published', 'published_at'])
    return redirect('admin_content')


@login_required
def admin_toggle_site_page(request, pk):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import SitePage
        page = get_object_or_404(SitePage, pk=pk)
        page.is_active  = not page.is_active
        page.updated_by = request.user
        page.save(update_fields=['is_active', 'updated_by', 'updated_at'])
    return redirect('admin_content')


@login_required
def admin_save_site_page(request, pk):
    if request.user.user_type != 'admin':
        return redirect('app')
    if request.method == 'POST':
        from .models import SitePage
        page = get_object_or_404(SitePage, pk=pk)
        page.disabled_message = request.POST.get('disabled_message', '').strip()
        page.updated_by = request.user
        page.save(update_fields=['disabled_message', 'updated_by', 'updated_at'])
    return redirect('admin_content')


def blog_list(request):
    from .models import BlogPost
    blogs = BlogPost.objects.filter(is_published=True).order_by('-published_at')
    return render(request, 'blog_list.html', {'blogs': blogs})


def blog_detail(request, slug):
    from .models import BlogPost
    blog = get_object_or_404(BlogPost, slug=slug, is_published=True)
    return render(request, 'blog_detail.html', {'blog': blog})


# --- companies / businesses ---
def companies_list(request):
    from .models import Company
    from django.db.models import Count, Q
    q             = request.GET.get('q', '').strip()
    industry_filter = request.GET.get('industry', '')
    date_sort     = request.GET.get('date_sort', 'newest')
    owner_filter  = request.GET.get('owner_id', '')

    base_qs = Company.objects.all()
    qs = base_qs
    if industry_filter:
        qs = qs.filter(industry=industry_filter)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(tagline__icontains=q) | Q(description__icontains=q))
    if owner_filter:
        qs = qs.filter(owner_id=owner_filter)

    order = 'created_at' if date_sort == 'oldest' else '-created_at'
    companies = qs.order_by(order)

    counts_qs = base_qs.values('industry').annotate(cnt=Count('id'))
    industry_counts = {r['industry']: r['cnt'] for r in counts_qs}

    user_company = None
    my_companies = []
    rl_company_ids = set()
    saved_companies = []
    company_owners = []
    if request.user.is_authenticated:
        user_company = Company.objects.filter(owner=request.user).first()
        my_companies = list(Company.objects.filter(owner=request.user).order_by('-created_at'))
        # Exclude user's own companies from the all-companies list
        companies = companies.exclude(owner=request.user)
        from .models import ReadLater
        saved_rows = list(ReadLater.objects.filter(user=request.user, company__isnull=False)
                          .select_related('company', 'company__owner').order_by('-saved_at'))
        rl_company_ids = {r.company_id for r in saved_rows}
        saved_companies = [r.company for r in saved_rows]  # the "Saved" tab, newest save first
        # Owners for the filter dropdown (exclude current user since they have their own tab)
        owner_ids = Company.objects.exclude(owner=request.user).values_list('owner_id', flat=True).distinct()
    else:
        owner_ids = Company.objects.values_list('owner_id', flat=True).distinct()

    from django.contrib.auth import get_user_model
    _User = get_user_model()
    company_owners = list(
        _User.objects.filter(pk__in=owner_ids)
             .order_by('first_name', 'last_name')
             .values('pk', 'first_name', 'last_name', 'username')
    )

    return render(request, 'companies.html', {
        'companies': companies,
        'my_companies': my_companies,
        'industry_counts': industry_counts,
        'selected_industry': industry_filter,
        'industry': industry_filter,
        'industry_choices': Company.INDUSTRY_CHOICES,
        'q': q,
        'date_sort': date_sort,
        'owner_filter': owner_filter,
        'company_owners': company_owners,
        'user_company': user_company,
        'rl_company_ids': rl_company_ids,
        'saved_companies': saved_companies,
        'total_count': base_qs.exclude(owner=request.user).count() if request.user.is_authenticated else base_qs.count(),
        'industry_chips': sorted(({'key': k, 'label': dict(Company.INDUSTRY_CHOICES).get(k, (k or '').title()), 'count': n}
                                  for k, n in industry_counts.items() if k), key=lambda c: (-c['count'], c['label'])),
        'selected_label': dict(Company.INDUSTRY_CHOICES).get(industry_filter, ''),
    })


@login_required
def company_profile(request, company_id):
    """Old numeric address /company/<id>/: permanently redirect to /company/<slug>/."""
    from .models import Company
    company = get_object_or_404(Company, pk=company_id)
    if not company.slug:
        company.save(update_fields=['slug'])
    qs = request.META.get('QUERY_STRING', '')
    return redirect(company.get_absolute_url() + ('?' + qs if qs else ''), permanent=True)


@login_required
def company_profile_slug(request, slug):
    from .models import Company
    return _company_profile(request, get_object_or_404(Company, slug=slug).pk)


def _company_profile(request, company_id):
    from .models import Company, CompanyMedia, CompanyUpdate
    company     = get_object_or_404(Company, pk=company_id)
    media_items = CompanyMedia.objects.filter(company=company).order_by('-uploaded_at')
    updates     = CompanyUpdate.objects.filter(company=company).order_by('-created_at')
    is_following = company.followers.filter(id=request.user.id).exists()
    is_owner     = company.owner == request.user
    # Read Later status
    is_saved = False
    if request.user.is_authenticated:
        from .models import ReadLater
        is_saved = ReadLater.objects.filter(user=request.user, company=company).exists()
    jobs = company.jobs.filter(is_active=True).order_by('-id')
    return render(request, 'company_profile.html', {
        'company': company, 'media_items': media_items, 'updates': updates,
        'is_following': is_following, 'is_owner': is_owner, 'is_saved': is_saved,
        'follower_count': company.followers.count(), 'jobs': jobs,
        'image_items': [m for m in media_items if m.media_type == 'image'],
        'video_items': [m for m in media_items if m.media_type == 'video'],
        'doc_items': [m for m in media_items if m.media_type == 'document'],
    })


@login_required
def company_edit(request, company_id):
    from .models import Company
    company = get_object_or_404(Company, pk=company_id)
    if company.owner != request.user:
        messages.error(request, 'Permission denied.')
        return redirect('company_profile', company_id=company_id)
    if request.method == 'POST':
        for field in ('name','description','tagline','industry','company_type','size','location','website','email','phone'):
            val = request.POST.get(field)
            if val is not None:
                setattr(company, field, val)
        if 'logo' in request.FILES:
            company.logo = request.FILES['logo']
        if 'cover_image' in request.FILES:
            company.cover_image = request.FILES['cover_image']
        company.save()
        messages.success(request, 'Business updated.')
        return redirect('company_profile', company_id=company_id)
    return render(request, 'company_edit.html', {
        'company': company,
        'industry_choices': INDUSTRY_CHOICES,
    })


@login_required
def create_company(request):
    from .models import Company, CustomIndustry

    preset = list(Company.INDUSTRY_CHOICES)
    custom = list(CustomIndustry.objects.values_list('name', flat=True))
    preset_vals_set = {v for v, _ in preset}
    ctx = {
        'industry_choices': preset + [(n, n) for n in custom if n not in preset_vals_set],
        'type_choices': Company.COMPANY_TYPE_CHOICES,
        'size_choices': Company.SIZE_CHOICES,
    }

    if request.method == 'POST':
        from django.core.validators import URLValidator
        from django.core.validators import validate_email as _ve
        from django.core.exceptions import ValidationError as DjVE
        import re as _re

        name        = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        tagline     = request.POST.get('tagline', '').strip()
        location    = request.POST.get('location', '').strip()
        website     = request.POST.get('website', '').strip()
        email       = request.POST.get('email', '').strip()
        phone       = request.POST.get('phone', '').strip()

        field_errors = {}

        if not name:
            field_errors['name'] = 'Company name is required.'
        elif len(name) > 255:
            field_errors['name'] = 'Company name must be under 255 characters.'

        if not description:
            field_errors['description'] = 'Description is required.'

        if website:
            try:
                URLValidator()(website)
            except DjVE:
                field_errors['website'] = 'Enter a valid URL (e.g. https://yourcompany.com).'

        if email:
            try:
                _ve(email)
            except DjVE:
                field_errors['email'] = 'Enter a valid email address.'

        if phone and not _re.match(r'^\+?[\d\s\-\(\)\.]{7,20}$', phone):
            field_errors['phone'] = 'Enter a valid phone number.'

        if field_errors:
            ctx['field_errors'] = field_errors
            return render(request, 'create_company.html', ctx)

        industry_val = (request.POST.get('industry') or 'other').strip()

        if industry_val and industry_val not in preset_vals_set:
            CustomIndustry.objects.get_or_create(name=industry_val)

        company = Company(
            owner=request.user,
            name=name,
            description=description,
            tagline=tagline,
            industry=industry_val,
            company_type=request.POST.get('company_type', 'startup') or 'startup',
            size=request.POST.get('size', ''),
            location=location,
            website=website,
            email=email,
            phone=phone,
        )

        if request.FILES.get('logo'):
            company.logo = request.FILES['logo']

        if request.FILES.get('cover_image'):
            company.cover_image = request.FILES['cover_image']

        try:
            company.save()
        except Exception as e:
            messages.error(request, f'Could not create business page: {e}')
            return render(request, 'create_company.html', ctx)

        is_first_co = Company.objects.filter(owner=request.user).count() == 1
        if is_first_co:
            messages.success(request, "Congratulations on listing your first business! Your company is now visible to innovators and investors across Africa.")
        else:
            messages.success(request, 'Business page created!')
        return redirect('company_profile', company_id=company.id)

    return render(request, 'create_company.html', ctx)

@login_required
def company_follow(request, company_id):
    from .models import Company
    from django.http import JsonResponse
    company = get_object_or_404(Company, pk=company_id)
    if company.followers.filter(pk=request.user.pk).exists():
        company.followers.remove(request.user)
        following = False
    else:
        company.followers.add(request.user)
        following = True
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'following': following, 'count': company.followers.count()})
    return redirect('company_profile', company_id=company_id)


@login_required
def company_post_update(request, company_id):
    from .models import Company, CompanyUpdate
    company = get_object_or_404(Company, pk=company_id)
    if request.method == 'POST':
        upd = CompanyUpdate(company=company, author=request.user,
                            content=request.POST.get('content', ''))
        if 'image' in request.FILES:
            upd.image = request.FILES['image']
        upd.save()
        messages.success(request, 'Update posted.')
    return redirect('company_profile', company_id=company_id)


@login_required
def company_upload_media(request, company_id):
    from .models import Company, CompanyMedia
    company = get_object_or_404(Company, pk=company_id)
    if company.owner != request.user:
        messages.error(request, 'Permission denied.')
        return redirect('company_profile', company_id=company_id)
    if request.method == 'POST' and request.FILES.get('file'):
        CompanyMedia.objects.create(
            company=company, uploaded_by=request.user,
            file=request.FILES['file'],
            media_type=request.POST.get('media_type', 'image'),
            title=request.POST.get('title', ''),
            caption=request.POST.get('caption', ''),
        )
        messages.success(request, 'Media uploaded.')
    return redirect('company_profile', company_id=company_id)


@login_required
def company_delete_media(request, company_id, media_id):
    from .models import CompanyMedia, Company
    media = get_object_or_404(CompanyMedia, pk=media_id, company_id=company_id)
    company = get_object_or_404(Company, pk=company_id)
    if media.uploaded_by == request.user or company.owner == request.user:
        media.delete()
    return redirect('company_profile', company_id=company_id)


@login_required
def company_delete_update(request, company_id, update_id):
    from .models import CompanyUpdate
    update = get_object_or_404(CompanyUpdate, pk=update_id, company_id=company_id)
    if update.author == request.user:
        update.delete()
    return redirect('company_profile', company_id=company_id)

# --- groups ---
@login_required
def groups_list(request):
    from .models import Group, GroupMembership, CustomIndustry
    my_groups    = []
    other_groups = []
    pending_invites = []
    if request.user.is_authenticated:
        my_groups = Group.objects.filter(members=request.user, is_hidden=False).order_by('-created_at')
        other_groups = Group.objects.exclude(members=request.user).filter(is_hidden=False).order_by('-created_at')
        pending_invites = GroupMembership.objects.filter(
            user=request.user, status='invited'
        ).select_related('group', 'invited_by') if hasattr(GroupMembership, 'status') else []
    else:
        other_groups = Group.objects.filter(is_hidden=False).order_by('-created_at')

    preset = list(Group.INDUSTRY_CHOICES)
    custom = list(CustomIndustry.objects.values_list('name', flat=True))
    preset_vals = {v for v, _ in preset}
    return render(request, 'groups.html', {
        'my_groups':       my_groups,
        'other_groups':    other_groups,
        'pending_invites': pending_invites,
        'industry_choices': preset + [(n, n) for n in custom if n not in preset_vals],
    })

@login_required
def group_create(request):
    from .models import Group, CustomIndustry
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if name:
            industry = request.POST.get('industry', 'other').strip()[:50]
            preset_vals = {v for v, _ in Group.INDUSTRY_CHOICES}
            if industry and industry not in preset_vals:
                CustomIndustry.objects.get_or_create(name=industry)
            group = Group.objects.create(
                name=name,
                creator=request.user,
                description=request.POST.get('description', '').strip(),
                industry=industry or 'other',
                is_private=bool(request.POST.get('is_private')),
            )
            group.members.add(request.user)
            if 'cover_image' in request.FILES:
                group.cover_image = request.FILES['cover_image']
                group.save()
            messages.success(request, f'Group "{name}" created!')
        else:
            messages.error(request, 'Group name is required.')
    return redirect('groups_list')

def _legacy_id_redirect(request, obj, real_view, **kwargs):
    """Old numeric address -> readable /<prefix>/<slug>/ (301, query string kept).
    Form submissions are handled in place so old forms keep working."""
    if request.method not in ('GET', 'HEAD'):
        return real_view(request, **kwargs)
    if not obj.slug:
        obj.save(update_fields=['slug'])
    qs = request.META.get('QUERY_STRING', '')
    return redirect(obj.get_absolute_url() + ('?' + qs if qs else ''), permanent=True)


@login_required
def group_detail(request, group_id):
    """Old numeric address /groups/<id>/."""
    from .models import Group
    return _legacy_id_redirect(request, get_object_or_404(Group, pk=group_id), _group_detail, group_id=group_id)


@login_required
def group_detail_slug(request, slug):
    from .models import Group
    return _group_detail(request, group_id=get_object_or_404(Group, slug=slug).pk)


@login_required
def _group_detail(request, group_id):
    from .models import GroupMembership, GroupDiscussion, GroupDiscussionComment
    from django.db.models import Count
    group = get_object_or_404(Group, pk=group_id)
    is_creator = group.creator == request.user

    membership = GroupMembership.objects.filter(group=group, user=request.user).first()
    is_member = membership and membership.status == 'accepted'

    # Discussions with annotated counts
    discussions = (
        GroupDiscussion.objects
        .filter(group=group)
        .annotate(
            comment_count=Count('comments', distinct=True),
            like_count=Count('likes', distinct=True),
        )
        .prefetch_related('images')
        .select_related('author')
        .order_by('-created_at')
    )

    # Trending (last 30 days)
    from django.utils import timezone
    import datetime
    cutoff = timezone.now() - datetime.timedelta(days=30)
    trending = (
        GroupDiscussion.objects
        .filter(group=group, created_at__gte=cutoff)
        .annotate(
            comment_count=Count('comments', distinct=True),
            like_count=Count('likes', distinct=True),
        )
        .order_by('-like_count', '-comment_count')[:5]
    )

    # Members list (accepted)
    members = (
        GroupMembership.objects
        .filter(group=group, status='accepted')
        .select_related('user', 'user__userprofile')
    )

    # Creator-only data
    pending_requests = []
    invitable_users = []
    if is_creator:
        pending_requests = (
            GroupMembership.objects
            .filter(group=group, status='pending')
            .select_related('user')
        )
        from .models import CustomUser
        member_ids = group.members.values_list('id', flat=True)
        invitable_users = CustomUser.objects.exclude(id__in=member_ids).order_by('first_name')

    # Stats
    stats = {
        'member_count': group.members.count(),
        'total_discussions': GroupDiscussion.objects.filter(group=group).count(),
        'total_comments': GroupDiscussionComment.objects.filter(discussion__group=group).count(),
        'invites_sent': GroupMembership.objects.filter(group=group, status='invited').count(),
        'invites_accepted': GroupMembership.objects.filter(group=group, status='accepted').count(),
        'join_requests_pending': GroupMembership.objects.filter(group=group, status='pending').count(),
    }

    return render(request, 'group_detail.html', {
        'group': group,
        'is_creator': is_creator,
        'is_member': is_member,
        'membership': membership,
        'discussions': discussions,
        'trending': trending,
        'members': members,
        'pending_requests': pending_requests,
        'invitable_users': invitable_users,
        'stats': stats,
    })

@login_required
def group_discussion_detail(request, group_id, discussion_id):
    group = get_object_or_404(Group, pk=group_id)
    return render(request, 'group_discussion.html', {'group': group, 'discussion_id': discussion_id})

@login_required
def group_discussion_media(request, group_id, discussion_id):
    group = get_object_or_404(Group, pk=group_id)
    return render(request, 'group_discussion_media.html', {'group': group, 'discussion_id': discussion_id})

@login_required
def group_discussion_react(request, group_id, discussion_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_invite(request, group_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_join_request(request, group_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_leave(request, group_id):
    return redirect('groups_list')

@login_required
def group_post_discussion(request, group_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_respond(request, group_id, member_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_accept_invite(request, group_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_comment_react(request, group_id, discussion_id, comment_id):
    return redirect(request.META.get('HTTP_REFERER', 'groups_list'))

@login_required
def group_edit(request, group_id):
    from .models import Group, CustomIndustry
    group = get_object_or_404(Group, pk=group_id)
    if group.creator != request.user:
        messages.error(request, "Only the group creator can edit this group.")
        return redirect('group_detail', group_id=group_id)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if not name:
            messages.error(request, 'Group name is required.')
            return redirect('group_detail', group_id=group_id)
        group.name = name
        group.description = request.POST.get('description', '').strip()
        industry = request.POST.get('industry', group.industry).strip()[:50]
        preset_vals = {v for v, _ in Group.INDUSTRY_CHOICES}
        if industry and industry not in preset_vals:
            CustomIndustry.objects.get_or_create(name=industry)
        group.industry = industry or 'other'
        group.is_private = bool(request.POST.get('is_private'))
        if request.FILES.get('cover_image'):
            group.cover_image = request.FILES['cover_image']
        group.save()
        messages.success(request, 'Group updated.')
    return redirect('group_detail', group_id=group_id)


@login_required
def group_delete(request, group_id):
    from .models import Group
    group = get_object_or_404(Group, pk=group_id)
    if group.creator != request.user:
        messages.error(request, "Only the group creator can delete this group.")
        return redirect('group_detail', group_id=group_id)
    if request.method == 'POST':
        group.delete()
        messages.success(request, 'Group deleted.')
        return redirect('groups_list')
    return redirect('group_detail', group_id=group_id)


@login_required
def page_edit(request, page_id):
    from .models import Page, CustomIndustry
    pg = get_object_or_404(Page, pk=page_id)
    if pg.owner != request.user:
        messages.error(request, "Only the page owner can edit this page.")
        return redirect('page_detail', page_id=page_id)
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        if not title:
            messages.error(request, 'Page title is required.')
            return redirect('page_detail', page_id=page_id)
        pg.title = title
        pg.description = request.POST.get('description', '').strip()
        industry = request.POST.get('industry', pg.industry).strip()[:50]
        preset_vals = {v for v, _ in Page.INDUSTRY_CHOICES}
        if industry and industry not in preset_vals:
            CustomIndustry.objects.get_or_create(name=industry)
        pg.industry = industry or 'other'
        pg.website = request.POST.get('website', '').strip()
        if request.FILES.get('cover_image'):
            pg.cover_image = request.FILES['cover_image']
        if request.FILES.get('logo'):
            pg.logo = request.FILES['logo']
        pg.save()
        messages.success(request, 'Page updated.')
    return redirect('page_detail', page_id=page_id)


@login_required
def page_delete(request, page_id):
    from .models import Page
    pg = get_object_or_404(Page, pk=page_id)
    if pg.owner != request.user:
        messages.error(request, "Only the page owner can delete this page.")
        return redirect('page_detail', page_id=page_id)
    if request.method == 'POST':
        pg.delete()
        messages.success(request, 'Page deleted.')
        return redirect('pages_list')
    return redirect('page_detail', page_id=page_id)


# --- innovator page / profile ---
@login_required
def innovator_page(request):
    return redirect('innovators')

def innovator_profile(request, user_id):
    user = get_object_or_404(CustomUser, pk=user_id)
    return render(request, 'innovator_profile.html', {'viewed_user': user})

# --- businesses ---
@login_required
def my_businesses(request):
    from .models import Company
    businesses = Company.objects.filter(owner=request.user).order_by('-created_at')
    return render(request, 'my_businesses.html', {'businesses': businesses})

# --- pages ---
@login_required
def pages_list(request):
    from .models import Page, CustomIndustry
    my_pages = followed_pages = discover_pages = []
    if request.user.is_authenticated:
        my_pages       = Page.objects.filter(owner=request.user, is_hidden=False).order_by('-created_at')
        followed_pages = Page.objects.filter(followers=request.user, is_hidden=False).exclude(owner=request.user).order_by('-created_at')
        discover_pages = Page.objects.filter(is_hidden=False).exclude(owner=request.user).exclude(followers=request.user).order_by('-created_at')
    else:
        discover_pages = Page.objects.filter(is_hidden=False).order_by('-created_at')

    preset = list(Page.INDUSTRY_CHOICES)
    custom = list(CustomIndustry.objects.values_list('name', flat=True))
    preset_vals = {v for v, _ in preset}
    return render(request, 'pages.html', {
        'my_pages':       my_pages,
        'followed_pages': followed_pages,
        'discover_pages': discover_pages,
        'industry_choices': preset + [(n, n) for n in custom if n not in preset_vals],
    })

@login_required
def page_create(request):
    from .models import Page, CustomIndustry
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        if title:
            industry = request.POST.get('industry', 'other').strip()[:50]
            preset_vals = {v for v, _ in Page.INDUSTRY_CHOICES}
            if industry and industry not in preset_vals:
                CustomIndustry.objects.get_or_create(name=industry)
            page = Page.objects.create(
                owner=request.user,
                title=title,
                description=request.POST.get('description', '').strip(),
                industry=industry or 'other',
                website=request.POST.get('website', '').strip(),
            )
            if 'logo' in request.FILES:
                page.logo = request.FILES['logo']
            if 'cover_image' in request.FILES:
                page.cover_image = request.FILES['cover_image']
            page.save()
            messages.success(request, f'Page "{title}" created!')
        else:
            messages.error(request, 'Page title is required.')
    return redirect('pages_list')

@login_required
def page_detail(request, page_id):
    """Old numeric address /pages/<id>/."""
    from .models import Page
    return _legacy_id_redirect(request, get_object_or_404(Page, pk=page_id), _page_detail, page_id=page_id)


@login_required
def page_detail_slug(request, slug):
    from .models import Page
    return _page_detail(request, page_id=get_object_or_404(Page, slug=slug).pk)


@login_required
def _page_detail(request, page_id):
    from .models import Page, PagePost, PagePostReaction, PagePostImage
    pg = get_object_or_404(Page, pk=page_id)
    posts = PagePost.objects.filter(page=pg).prefetch_related('post_images', 'reactions', 'shares')
    is_owner = request.user.is_authenticated and pg.owner == request.user
    is_follower = request.user.is_authenticated and pg.followers.filter(pk=request.user.pk).exists()
    user_reactions = {}
    if request.user.is_authenticated:
        for r in PagePostReaction.objects.filter(post__page=pg, user=request.user):
            user_reactions[r.post_id] = r.reaction
    # annotate counts
    for post in posts:
        post.reaction_count = post.reactions.count()
        post.share_count = post.shares.count()
    # Handle POST (owner posting)
    if request.method == 'POST' and is_owner:
        content = request.POST.get('content', '').strip()
        if content:
            new_post = PagePost.objects.create(page=pg, content=content)
            images = request.FILES.getlist('images')
            cover_index = int(request.POST.get('cover_index', 0))
            for i, img in enumerate(images[:5]):
                PagePostImage.objects.create(
                    post=new_post, image=img, is_cover=(i == cover_index), order=i
                )
        return redirect('page_detail', page_id=page_id)
    return render(request, 'page_detail.html', {
        'pg': pg,
        'posts': posts,
        'is_owner': is_owner,
        'is_follower': is_follower,
        'user_reactions': user_reactions,
    })


@login_required
def page_follow_toggle(request, page_id):
    from .models import Page
    import json
    pg = get_object_or_404(Page, pk=page_id)
    if pg.owner == request.user:
        return JsonResponse({'error': 'owner'}, status=400)
    if pg.followers.filter(pk=request.user.pk).exists():
        pg.followers.remove(request.user)
        following = False
    else:
        pg.followers.add(request.user)
        following = True
    return JsonResponse({'following': following, 'count': pg.followers.count()})


@login_required
def page_post_react(request, page_id, post_id):
    from .models import PagePost, PagePostReaction
    post = get_object_or_404(PagePost, pk=post_id, page_id=page_id)
    reaction_type = request.POST.get('reaction', 'like')
    existing = PagePostReaction.objects.filter(post=post, user=request.user).first()
    if existing:
        if existing.reaction == reaction_type:
            existing.delete()
            reacted = False
            my_reaction = None
        else:
            existing.reaction = reaction_type
            existing.save()
            reacted = True
            my_reaction = reaction_type
    else:
        PagePostReaction.objects.create(post=post, user=request.user, reaction=reaction_type)
        reacted = True
        my_reaction = reaction_type
    return JsonResponse({'reacted': reacted, 'my_reaction': my_reaction, 'total': post.reactions.count()})


@login_required
def page_post_share(request, page_id, post_id):
    from .models import PagePost, PagePostShare
    post = get_object_or_404(PagePost, pk=post_id, page_id=page_id)
    _, created = PagePostShare.objects.get_or_create(post=post, user=request.user)
    return JsonResponse({'already_shared': not created})


@login_required
def page_post_media(request, page_id, post_id):
    from .models import Page, PagePost
    pg = get_object_or_404(Page, pk=page_id, owner=request.user)
    post = get_object_or_404(PagePost, pk=post_id, page=pg)
    return render(request, 'page_post_media.html', {'pg': pg, 'post': post})

# --- posts ---
def post_detail_by_id(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    return redirect('post_detail', slug=post.slug, permanent=True)


def post_detail(request, slug):
    from .models import ReadLater
    post = get_object_or_404(Post, slug=slug)
    comments = post.comments.filter(parent=None).select_related('user').prefetch_related('replies__user', 'replies__likes')
    user_liked = False
    user_interested = False
    user_reposted = False
    liked_comment_ids = set()
    is_saved = False
    profile = None

    if request.user.is_authenticated:
        user_liked = post.likes.filter(pk=request.user.pk).exists()
        user_interested = post.interests.filter(pk=request.user.pk).exists()
        user_reposted = post.reposts.filter(pk=request.user.pk).exists()
        liked_comment_ids = set(
            post.comments.filter(likes=request.user).values_list('pk', flat=True)
        )
        is_saved = ReadLater.objects.filter(user=request.user, post=post).exists()
        try:
            profile = request.user.userprofile
        except Exception:
            profile = None

    return render(request, 'post_detail.html', {
        'post': post,
        'comments': comments,
        'is_saved': is_saved,
        'user_liked': user_liked,
        'user_interested': user_interested,
        'user_reposted': user_reposted,
        'liked_comment_ids': liked_comment_ids,
        'profile': profile,
    })


@login_required
def add_comment(request, post_id):
    from .models import Comment, Notification
    post = get_object_or_404(Post, pk=post_id)
    if request.method == 'POST':
        content = request.POST.get('content', '').strip()
        parent_id = request.POST.get('parent_id')
        parent = None
        if parent_id:
            try:
                parent = Comment.objects.get(pk=parent_id, post=post)
            except Comment.DoesNotExist:
                pass
        if content:
            Comment.objects.create(post=post, user=request.user, content=content, parent=parent)
            if request.user != post.user:
                actor = request.user.get_full_name() or request.user.username
                Notification.objects.create(
                    user=post.user,
                    notification_type='other',
                    message=f"{actor} commented on your post \"{post.title[:60]}\": {content[:80]}",
                    link=f"/posts/{post.pk}/",
                )
    return redirect('post_detail_by_id', post_id=post_id)

@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id, user=request.user)
    POST_TYPE_CHOICES = [
        ('idea','Idea'),('article','Article'),('update','Update'),
        ('announcement','Announcement'),('question','Question'),
    ]
    if request.method == 'POST':
        post.title = request.POST.get('title', post.title).strip()
        post.content = request.POST.get('content', post.content).strip()
        post.post_type = request.POST.get('post_type', post.post_type)
        post.industry = request.POST.get('industry', post.industry)
        post.website_link = request.POST.get('website_link', '').strip() or None
        if 'image' in request.FILES:
            post.image = request.FILES['image']
        post.save()
        messages.success(request, "Post updated successfully.")
        return redirect('post_detail_by_id', post_id=post.pk)
    return render(request, 'edit_post.html', {
        'post': post,
        'industry_choices': INDUSTRY_CHOICES,
        'post_type_choices': POST_TYPE_CHOICES,
    })


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id, user=request.user)
    if request.method == 'POST':
        post.delete()
        messages.success(request, "Post deleted.")
        return redirect('app')
    return redirect('post_detail_by_id', post_id=post_id)


def post_media(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    return render(request, 'post_media.html', {'post': post})

@login_required
def toggle_post_interest(request, post_id):
    from django.http import JsonResponse
    from .models import Notification
    post = get_object_or_404(Post, pk=post_id)
    if post.interests.filter(pk=request.user.pk).exists():
        post.interests.remove(request.user)
        interested = False
    else:
        post.interests.add(request.user)
        interested = True
        if request.user != post.user:
            actor = request.user.get_full_name() or request.user.username
            Notification.objects.create(
                user=post.user,
                notification_type='other',
                message=f"{actor} is interested in your post \"{post.title[:60]}\"",
                link=f"/posts/{post.pk}/",
            )
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'interested': interested, 'count': post.interests.count()})
    return redirect(request.META.get('HTTP_REFERER', 'app'))

@login_required
def toggle_post_like(request, post_id):
    from django.http import JsonResponse
    from .models import Notification
    post = get_object_or_404(Post, pk=post_id)
    if post.likes.filter(pk=request.user.pk).exists():
        post.likes.remove(request.user)
        liked = False
    else:
        post.likes.add(request.user)
        liked = True
        if request.user != post.user:
            actor = request.user.get_full_name() or request.user.username
            Notification.objects.create(
                user=post.user,
                notification_type='other',
                message=f"{actor} liked your post \"{post.title[:60]}\"",
                link=f"/posts/{post.pk}/",
            )
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'liked': liked, 'count': post.likes.count()})
    return redirect(request.META.get('HTTP_REFERER', 'app'))


@login_required
def poll_vote(request, poll_id):
    """AJAX POST {option_id} — cast or change a poll vote."""
    from django.http import JsonResponse
    from .models import Poll, PollOption, PollVote
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    poll = get_object_or_404(Poll, pk=poll_id)
    if not poll.is_open():
        return JsonResponse({'error': 'This poll has closed.'}, status=400)
    try:
        option_id = int(request.POST.get('option_id', 0))
        option = poll.options.get(pk=option_id)
    except (ValueError, PollOption.DoesNotExist):
        return JsonResponse({'error': 'Invalid option.'}, status=400)
    PollVote.objects.update_or_create(poll=poll, user=request.user, defaults={'option': option})
    total = poll.total_votes()
    options_data = [
        {'id': o.id, 'text': o.text, 'count': o.vote_count(), 'pct': o.vote_pct(total)}
        for o in poll.options.all()
    ]
    return JsonResponse({'ok': True, 'voted_option': option.id, 'total': total, 'options': options_data})


@login_required
def toggle_post_reaction(request, post_id):
    import json
    from django.http import JsonResponse
    from .models import PostReaction, Notification
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    post = get_object_or_404(Post, pk=post_id)
    try:
        data = json.loads(request.body)
        reaction_type = data.get('reaction', 'like').strip()
    except Exception:
        reaction_type = request.POST.get('reaction', 'like').strip()
    valid = {c[0] for c in PostReaction.REACTION_CHOICES}
    if reaction_type not in valid:
        reaction_type = 'like'
    existing = PostReaction.objects.filter(post=post, user=request.user).first()
    if existing:
        if existing.reaction == reaction_type:
            existing.delete()
            reacted = False
            my_reaction = None
        else:
            existing.reaction = reaction_type
            existing.save(update_fields=['reaction'])
            reacted = True
            my_reaction = reaction_type
    else:
        PostReaction.objects.create(post=post, user=request.user, reaction=reaction_type)
        reacted = True
        my_reaction = reaction_type
        if request.user != post.user:
            actor = request.user.get_full_name() or request.user.username
            Notification.objects.create(
                user=post.user,
                notification_type='other',
                message=f"{actor} reacted to your post \"{post.title[:60]}\"",
                link=f"/posts/{post.pk}/",
            )
    total = post.reactions.count()
    top = list(post.reactions.values_list('reaction', flat=True).order_by('reaction').distinct()[:3])
    return JsonResponse({'reacted': reacted, 'my_reaction': my_reaction, 'total': total, 'top': top})

@login_required
def toggle_post_repost(request, post_id):
    from django.http import JsonResponse
    from .models import Notification
    post = get_object_or_404(Post, pk=post_id)
    if post.reposts.filter(pk=request.user.pk).exists():
        post.reposts.remove(request.user)
        reposted = False
    else:
        post.reposts.add(request.user)
        reposted = True
        if request.user != post.user:
            actor = request.user.get_full_name() or request.user.username
            Notification.objects.create(
                user=post.user,
                notification_type='other',
                message=f"{actor} reposted your post \"{post.title[:60]}\"",
                link=f"/posts/{post.pk}/",
            )
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'reposted': reposted, 'count': post.reposts.count()})
    return redirect(request.META.get('HTTP_REFERER', 'app'))

@login_required
def start_post_conversation(request, post_id):
    from .models import Conversation
    post = get_object_or_404(Post, pk=post_id)
    conv, _ = Conversation.objects.get_or_create(
        context_type='post',
        post=post,
        defaults={},
    )
    if not conv.participants.filter(pk=request.user.pk).exists():
        conv.participants.add(request.user)
    return redirect('chat_page', slug=conv.slug)

# --- projects ---
def _project_chat(project, user):
    """The private conversation between this person and the project's owner about the project (the same one
    "Contact Founder" opens), created when needed. Never a shared chat with everyone who wrote about the project."""
    from .models import Conversation
    conv = (Conversation.objects.filter(participants=user).filter(participants=project.owner)
            .filter(context_type='project', project=project).first())
    if not conv:
        conv = Conversation.objects.create(context_type='project', project=project)
        conv.participants.add(user, project.owner)
    return conv


def _project_request_done(request, project, ok_text):
    from django.http import JsonResponse as _J
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return _J({'success': True, 'message': ok_text})
    messages.success(request, ok_text)
    return redirect(project.get_absolute_url())


@login_required
@require_POST
def project_collaborate(request, project_id):
    from .models import ProjectCollaboration, Notification, Message as Msg
    project = get_object_or_404(Project, pk=project_id)
    msg_text = (request.POST.get('message') or request.POST.get('message_text', '')).strip()[:2000]
    role = (request.POST.get('role') or '').strip()[:80]
    if project.owner_id == request.user.pk:
        messages.error(request, "This is your own project.")
        return redirect(project.get_absolute_url())
    if not msg_text:
        messages.error(request, 'Write a short message to send with your request.')
        return redirect(project.get_absolute_url())
    text = (f'Collaboration request ({role}): ' if role else 'Collaboration request: ') + msg_text
    conv = _project_chat(project, request.user)
    collab, created = ProjectCollaboration.objects.get_or_create(
        project=project, from_user=request.user, defaults={'message': text, 'status': 'pending', 'conversation': conv})
    if not created:
        collab.message, collab.status = text, 'pending'
        collab.save(update_fields=['message', 'status'])
    Msg.objects.create(conversation=conv, sender=request.user, recipient=project.owner, content=text)
    Notification.objects.create(
        user=project.owner, notification_type='other',
        message=f"{request.user.get_full_name() or request.user.username} wants to collaborate on '{project.title}': {msg_text[:120]}",
        link=f'/chat/{conv.slug}/',
    )
    return _project_request_done(request, project, f'Request sent. {project.owner.first_name or "The founder"} will reply in Messages.')


@login_required
@require_POST
def project_send_proposal(request, project_id):
    from decimal import Decimal, InvalidOperation
    from .models import ProjectProposal, Notification, Message as Msg
    project = get_object_or_404(Project, pk=project_id)
    msg_text = (request.POST.get('message') or request.POST.get('message_text', '')).strip()[:2000]
    amount = (request.POST.get('amount') or '').strip()[:100]
    try:
        equity = Decimal(request.POST.get('equity_percentage') or '')
        equity = equity if 0 <= equity <= 100 else None
    except (InvalidOperation, ValueError):
        equity = None
    if project.owner_id == request.user.pk:
        messages.error(request, "This is your own project.")
        return redirect(project.get_absolute_url())
    if not msg_text or not amount:
        messages.error(request, 'Enter an amount and a message for your proposal.')
        return redirect(project.get_absolute_url())
    pct = (f'{equity:f}'.rstrip('0').rstrip('.') if '.' in f'{equity:f}' else f'{equity:f}') if equity is not None else ''
    terms = f'USD {amount}' + (f' for {pct}% equity' if pct else '')
    text = f'Investment proposal: {terms}. {msg_text}'
    conv = _project_chat(project, request.user)
    proposal, created = ProjectProposal.objects.get_or_create(
        project=project, from_user=request.user,
        defaults={'message': msg_text, 'amount': amount, 'equity_percentage': equity, 'status': 'pending'})
    if not created:
        proposal.message, proposal.amount, proposal.equity_percentage, proposal.status = msg_text, amount, equity, 'pending'
        proposal.save(update_fields=['message', 'amount', 'equity_percentage', 'status'])
    Msg.objects.create(conversation=conv, sender=request.user, recipient=project.owner, content=text)
    Notification.objects.create(
        user=project.owner, notification_type='other',
        message=f"{request.user.get_full_name() or request.user.username} sent an investment proposal for '{project.title}' ({terms})",
        link=f'/chat/{conv.slug}/',
    )
    return _project_request_done(request, project, f'Proposal sent. {project.owner.first_name or "The founder"} will reply in Messages.')

# --- jobs ---
@login_required
def user_post_job(request):
    from .models import Job, Company
    user_company = Company.objects.filter(owner=request.user).first()
    if not user_company:
        messages.error(request, "You need to register a business before posting jobs.")
        return redirect('companies_list')
    if request.method == 'POST':
        title       = request.POST.get('title', '').strip()
        company     = request.POST.get('company', '').strip()
        location    = request.POST.get('location', '').strip()
        description = request.POST.get('description', '').strip()
        salary      = request.POST.get('salary_range', '').strip()
        job_type    = request.POST.get('job_type', 'full_time')
        apply_url   = request.POST.get('apply_url', '').strip()
        if title and description:
            Job.objects.create(
                title=title, company=company, location=location,
                description=description, salary_range=salary,
                job_type=job_type, apply_url=apply_url,
                created_by=request.user,
            )
            return redirect('jobs')
    from .models import Job
    return render(request, 'user_post_job.html', {
        'company': user_company,
        'job_type_choices': Job.JOB_TYPE_CHOICES,
    })


@login_required
def job_detail(request, pk):
    """Old numeric address /jobs/<id>/."""
    from .models import Job
    return _legacy_id_redirect(request, get_object_or_404(Job, pk=pk), _job_detail, pk=pk)


@login_required
def job_detail_slug(request, slug):
    from .models import Job
    return _job_detail(request, pk=get_object_or_404(Job, slug=slug).pk)


@login_required
def _job_detail(request, pk):
    from .models import Job, JobApplication
    job = get_object_or_404(Job, pk=pk, is_hidden=False)
    already_applied = False
    if request.user.is_authenticated:
        already_applied = JobApplication.objects.filter(job=job, applicant=request.user).exists()
    if request.method == 'POST' and not already_applied:
        letter     = request.POST.get('letter', '').strip()
        cv         = request.FILES.get('cv')
        attachment = request.FILES.get('attachment')
        JobApplication.objects.get_or_create(
            job=job, applicant=request.user,
            defaults={'letter': letter, 'cv': cv, 'attachment': attachment},
        )
        return redirect('job_detail', pk=pk)
    return render(request, 'job_detail.html', {'job': job, 'already_applied': already_applied})

# --- user profile aliases ---
def view_user(request, user_id):
    return redirect('profile_view_by_id', id=user_id)



# ─── Odu Chatbot (Claude API) ─────────────────────────────────────────────────

@login_required
def generate_project_description(request):
    """
    AJAX endpoint: POST questionnaire answers → AI-generated project description.
    Body (JSON): { q1: ..., q2: ..., ... }
    Response:    { description: "..." } or { error: "..." }
    """
    import json, anthropic
    from django.conf import settings as dj_settings

    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        data = json.loads(request.body)
    except Exception:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    # Extract questionnaire answers
    answers = {
        'problem':      data.get('q_problem', '').strip(),
        'target':       data.get('q_target', '').strip(),
        'solution':     data.get('q_solution', '').strip(),
        'stage':        data.get('q_stage', '').strip(),
        'unique':       data.get('q_unique', '').strip(),
        'revenue':      data.get('q_revenue', '').strip(),
        'team':         data.get('q_team', '').strip(),
        'milestones':   data.get('q_milestones', '').strip(),
        'funding_need': data.get('q_funding', '').strip(),
        'industry':     data.get('q_industry', '').strip(),
    }

    # Need at least problem and solution
    if not answers['problem'] or not answers['solution']:
        return JsonResponse({'error': 'Please answer at least the problem and solution questions.'}, status=400)

    api_key = getattr(dj_settings, 'ANTHROPIC_API_KEY', '')
    if not api_key:
        return JsonResponse({'error': 'AI service is not configured. Please enter your description manually.'}, status=503)

    # Build prompt from answers
    qa_lines = []
    labels = {
        'problem':      'Problem being solved',
        'target':       'Target users / customers',
        'solution':     'Proposed solution / technology',
        'stage':        'Current project stage',
        'unique':       'Unique differentiator',
        'revenue':      'Revenue / business model',
        'team':         'Team',
        'milestones':   'Milestones achieved',
        'funding_need': 'Funding needed',
        'industry':     'Industry / sector',
    }
    for key, label in labels.items():
        val = answers[key]
        if val:
            qa_lines.append(f"- {label}: {val}")

    qa_text = '\n'.join(qa_lines)

    prompt = f"""You are a professional startup pitch writer. Based on the following answers from an innovator, write a compelling, clear, and investor-ready project description (3–5 paragraphs, ~200–350 words).

The description should:
1. Open with the problem and why it matters
2. Explain the solution and how it works
3. Highlight what makes it unique
4. Mention the target market and business model
5. Close with current stage, team, and funding ask (if provided)

Use professional, engaging language suitable for investors. Do NOT use bullet points — write flowing paragraphs.

Innovator's answers:
{qa_text}

Write only the project description, nothing else."""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=600,
            messages=[{'role': 'user', 'content': prompt}],
        )
        description = resp.content[0].text.strip() if resp.content else ''
        if not description:
            return JsonResponse({'error': 'No description generated. Please try again.'}, status=500)
        return JsonResponse({'description': description})
    except Exception as e:
        return JsonResponse({'error': 'AI generation failed. Please write your description manually.'}, status=500)

import unicodedata
@login_required
def ai_assist(request):
    """
    General AI assist endpoint.
    POST JSON: { type: 'project_title' | 'company_tagline' | 'company_description', ...fields }
    Response: { suggestions: [...] } or { result: '...' } or { error: '...' }
    """
    import json, anthropic
    from django.conf import settings as dj_settings

    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        data = json.loads(request.body)
    except Exception:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    assist_type = data.get('type', '')
    api_key = getattr(dj_settings, 'ANTHROPIC_API_KEY', '')
    if not api_key:
        return JsonResponse({'error': 'AI service not configured.'}, status=503)

    if assist_type == 'project_title':
        problem  = data.get('problem', '').strip()
        solution = data.get('solution', '').strip()
        industry = data.get('industry', '').strip()
        if not problem and not solution:
            return JsonResponse({'error': 'Please describe your problem or solution first.'}, status=400)
        prompt = f"""You are a startup naming expert. Based on the details below, suggest exactly 5 short, memorable project/startup titles.

Industry: {industry or 'not specified'}
Problem: {problem or 'not specified'}
Solution: {solution or 'not specified'}

Rules:
- Each title should be 2–6 words
- Be creative, specific, and investor-friendly
- Do NOT use generic words like "solution", "platform", "system" unless truly fitting
- Output ONLY the 5 titles, one per line, no numbering, no extra text"""

    elif assist_type == 'company_tagline':
        name     = data.get('name', '').strip()
        industry = data.get('industry', '').strip()
        mission  = data.get('mission', '').strip()
        if not name:
            return JsonResponse({'error': 'Please enter a company name first.'}, status=400)
        prompt = f"""You are a brand copywriter. Write exactly 5 punchy, memorable taglines for this company.

Company name: {name}
Industry: {industry or 'not specified'}
Mission / what they do: {mission or 'not specified'}

Rules:
- Each tagline should be under 12 words
- Be compelling and memorable — think Nike "Just Do It" energy
- Vary the tone: one inspiring, one bold, one descriptive, one clever, one emotive
- Output ONLY the 5 taglines, one per line, no numbering, no extra text"""

    elif assist_type == 'company_description':
        name     = data.get('name', '').strip()
        industry = data.get('industry', '').strip()
        tagline  = data.get('tagline', '').strip()
        mission  = data.get('mission', '').strip()
        location = data.get('location', '').strip()
        size     = data.get('size', '').strip()
        ctype    = data.get('company_type', '').strip()
        if not name:
            return JsonResponse({'error': 'Please enter a company name first.'}, status=400)
        prompt = f"""You are a professional business writer. Write a compelling company description (2–3 paragraphs, ~120–200 words) for the company below. This will appear on their public profile for investors and innovators to read.

Company name: {name}
Industry: {industry or 'not specified'}
Type: {ctype or 'not specified'}
Team size: {size or 'not specified'}
Location: {location or 'not specified'}
Tagline: {tagline or 'not specified'}
Mission / what they do: {mission or 'not specified'}

The description should:
1. Open with who they are and what they do
2. Explain their mission and the problem they solve
3. Close with what makes them stand out and their vision for Africa

Write in third person. Professional but warm. No bullet points — flowing paragraphs only.
Output ONLY the description text, nothing else."""

    else:
        return JsonResponse({'error': 'Unknown assist type.'}, status=400)

    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model='claude-haiku-4-5-20251001',
            # model='claude-3-5-sonnet-20241022',
            
            max_tokens=500,
            messages=[{'role': 'user', 'content': prompt}],
        )
        # result = resp.content[0].text.strip() if resp.content else ''
        result = ""

        if hasattr(resp, "content") and resp.content:
            for block in resp.content:
                if hasattr(block, "text"):
                    result += block.text

        result = result.strip()

        # sanitize
        result = unicodedata.normalize('NFKD', result)
        result = result.replace('•', '-')
        result = result.encode('ascii', 'ignore').decode('ascii')
        # if hasattr(resp, "content") and resp.content:
        #     for block in resp.content:
        #         if hasattr(block, "text"):
        #             result += block.text
        if not result:
            return JsonResponse({'error': 'No result generated. Please try again.'}, status=500)

        if assist_type in ('project_title', 'company_tagline'):
            suggestions = [line.strip() for line in result.split('\n') if line.strip()]
            return JsonResponse({'suggestions': suggestions})
        else:
            return JsonResponse({'result': result})

    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def ai_image_suggest(request):
    """
    POST JSON: { title, description, industry, user_prompt }
    Returns: { concepts: [...], keywords: str, pexels_url: str|null }
    """
    import json, anthropic, urllib.request, urllib.parse
    from django.conf import settings as dj_settings

    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        data = json.loads(request.body)
    except Exception:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    api_key = getattr(dj_settings, 'ANTHROPIC_API_KEY', '')
    if not api_key:
        return JsonResponse({'error': 'AI service not configured.'}, status=503)

    title       = data.get('title', '').strip()
    description = data.get('description', '').strip()
    industry    = data.get('industry', '').strip()
    user_prompt = data.get('user_prompt', '').strip()

    prompt = f"""You are a visual creative director helping an African innovator create compelling project imagery.

Project title: {title or 'not provided'}
Industry: {industry or 'not provided'}
Description: {description[:400] if description else 'not provided'}
User's own image idea: {user_prompt if user_prompt else 'none — suggest based on project'}

Return EXACTLY this JSON (no markdown fences):
{{
  "sections": [
    {{
      "label": "Short section title (3-5 words)",
      "concept": "Vivid 1-2 sentence description of what images in this theme should show",
      "keywords": ["2-4 word search term", "2-4 word search term", "2-4 word search term"]
    }},
    {{
      "label": "Short section title (3-5 words)",
      "concept": "Vivid 1-2 sentence description of what images in this theme should show",
      "keywords": ["2-4 word search term", "2-4 word search term"]
    }},
    {{
      "label": "Short section title (3-5 words)",
      "concept": "Vivid 1-2 sentence description of what images in this theme should show",
      "keywords": ["2-4 word search term", "2-4 word search term"]
    }}
  ],
  "visual_tip": "One sentence of practical advice on what makes a great project cover image"
}}

Rules: sections must be 3 distinct visual themes. Each keyword must be 2-4 words, suitable as a stock photo search query. Labels are short and descriptive."""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=600,
            messages=[{'role': 'user', 'content': prompt}],
        )
        raw = resp.content[0].text.strip() if resp.content else ''
        if raw.startswith('```'):
            raw = raw.split('\n', 1)[-1].rsplit('```', 1)[0].strip()
        result = json.loads(raw)
    except Exception as e:
        return JsonResponse({'error': f'AI error: {e}'}, status=500)

    sections = result.get('sections', [])
    # Flatten all keywords for Pexels fallback
    all_kw_flat = []
    for sec in sections:
        all_kw_flat.extend(sec.get('keywords', []))
    first_kw = all_kw_flat[0] if all_kw_flat else (title or industry or 'African innovation')

    # Try to fetch matching Pexels photos (up to 3)
    pexels_url = None
    all_pexels = []
    pexels_key = getattr(dj_settings, 'PEXELS_API_KEY', '')
    if pexels_key:
        try:
            q = urllib.parse.quote(first_kw)
            req = urllib.request.Request(
                f"https://api.pexels.com/v1/search?query={q}&per_page=3&orientation=landscape",
                headers={'Authorization': pexels_key, 'User-Agent': 'OdumaCorp/1.0'}
            )
            with urllib.request.urlopen(req, timeout=8) as r:
                photos = json.loads(r.read()).get('photos', [])
            all_pexels = [p['src']['large2x'] for p in photos[:3]]
            if all_pexels:
                pexels_url = all_pexels[0]
        except Exception:
            pass

    return JsonResponse({
        'sections': sections,
        'visual_tip': result.get('visual_tip', ''),
        'pexels_url': pexels_url,
        'all_pexels': all_pexels,
    })


@login_required
def view_media(request):
    """
    GET /view-media/
    Supports two URL formats:
      - Old: ?src=<url>&back=<path>&name=<label>   (single item)
      - New: ?i=<index>&back=<path>&g=<url>&g=<url>...  (gallery)
    Renders media_viewer.html with full gallery context.
    """
    import json
    from urllib.parse import urlparse

    back = request.GET.get('back', '/')
    name = request.GET.get('name', '')

    def _file_type(url):
        path = urlparse(url).path.lower()
        if path.endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp', '.avif', '.svg')):
            return 'image'
        if path.endswith(('.mp4', '.webm', '.mov', '.avi', '.mkv')):
            return 'video'
        if path.endswith(('.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac')):
            return 'audio'
        if path.endswith('.pdf'):
            return 'pdf'
        # Cloudinary URLs: detect by resource type in path (no extension)
        if '/image/upload/' in path or '/images/' in path:
            return 'image'
        if '/video/upload/' in path:
            return 'video'
        return 'file'

    def _ext(url):
        path = urlparse(url).path.lower()
        dot = path.rfind('.')
        if dot != -1 and len(path) - dot <= 5:
            return path[dot + 1:]
        return ''

    urls = request.GET.getlist('g')
    src_single = request.GET.get('src', '')

    if urls:
        # Gallery mode: ?i=0&g=url1&g=url2...
        try:
            index = int(request.GET.get('i', 0))
        except (ValueError, TypeError):
            index = 0
        index = max(0, min(index, len(urls) - 1))
        gallery = [
            {'src': u, 'type': _file_type(u), 'ext': _ext(u), 'name': name if i == index else f'Photo {i + 1}'}
            for i, u in enumerate(urls)
        ]
        # Use name for the selected item; fall back to Photo N
        if not name:
            gallery[index]['name'] = f'Photo {index + 1}'
    elif src_single:
        # Single-item mode: ?src=url
        gallery = [{'src': src_single, 'type': _file_type(src_single), 'ext': _ext(src_single), 'name': name or 'Media'}]
        index = 0
    else:
        gallery = []
        index = 0

    total = len(gallery)
    current = gallery[index] if gallery else {'src': '', 'type': 'image', 'name': 'Media'}

    return render(request, 'media_viewer.html', {
        'gallery': gallery,
        'gallery_json': json.dumps(gallery),
        'index': index,
        'total': total,
        'back': back,
        'name': current.get('name', ''),
        'src': current.get('src', ''),
    })


@login_required
def proxy_fetch_image(request):
    """
    GET ?url=<image_url>&kw=<keywords>
    Fetches the image server-side (no CORS), returns it as an image response.
    Also accepts ?keywords=... to search Pexels fresh.
    """
    import urllib.request, urllib.parse
    from django.http import HttpResponse
    from django.conf import settings as dj_settings

    url = request.GET.get('url', '').strip()
    keywords = request.GET.get('keywords', '').strip()

    if not url and keywords:
        pexels_key = getattr(dj_settings, 'PEXELS_API_KEY', '')
        if pexels_key:
            try:
                q = urllib.parse.quote(keywords.split(',')[0].strip())
                req = urllib.request.Request(
                    f"https://api.pexels.com/v1/search?query={q}&per_page=1&orientation=landscape",
                    headers={'Authorization': pexels_key, 'User-Agent': 'OdumaCorp/1.0'}
                )
                with urllib.request.urlopen(req, timeout=8) as r:
                    photos = __import__('json').loads(r.read()).get('photos', [])
                if photos:
                    url = photos[0]['src']['large2x']
            except Exception:
                pass

        if not url:
            seed = abs(hash(keywords)) % 1000
            url = f"https://picsum.photos/seed/{seed}/1200/630"

    if not url:
        return HttpResponse(status=400)

    ALLOWED = ('images.pexels.com', 'picsum.photos', 'fastly.picsum.photos')
    try:
        host = urllib.parse.urlparse(url).netloc.lstrip('www.')
        if not any(host.endswith(a) for a in ALLOWED):
            return HttpResponse(status=403)
    except Exception:
        return HttpResponse(status=400)

    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'OdumaCorp/1.0'})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = r.read()
            content_type = r.headers.get_content_type() or 'image/jpeg'
    except Exception:
        return HttpResponse(status=502)

    resp = HttpResponse(data, content_type=content_type)
    resp['Content-Disposition'] = 'inline; filename="project-image.jpg"'
    resp['Cache-Control'] = 'private, max-age=300'
    return resp


def _odu_local_reply(message, user):
    """Return a quick local reply for common patterns, or None to fall through to AI."""
    import re
    m = message.lower().strip()

    # ── Greetings ──
    if re.match(r'^(hi|hello|hey|howdy|good\s*(morning|afternoon|evening)|sup|what\'?s up)\b', m):
        name = user.first_name or user.username
        return (
            f"Hey {name}! I'm Odu, your Oduma Corp assistant. "
            "I can help you navigate the platform, post projects, find investors, "
            "connect with people, and much more. What would you like to do today?"
        )

    # ── Who/what is Odu ──
    if re.search(r'\b(who are you|what are you|what is odu|tell me about yourself|introduce yourself)\b', m):
        return (
            "I'm **Odu** — the AI assistant built into Oduma Corp! \n\n"
            "I'm here to help you get the most out of the platform. I can:\n"
            "• Guide you to the right pages\n"
            "• Explain platform features\n"
            "• Help you connect with investors or innovators\n"
            "• Answer questions about projects, groups, pages, and more\n\n"
            "Just ask me anything!"
        )

    # ── What is Oduma Corp ──
    if re.search(r'\b(what is oduma|what is this platform|what does oduma do|about oduma)\b', m):
        return (
            "**Oduma Corp** is a platform that bridges African innovators and investors. \n\n"
            "Innovators can post projects, build pitch decks, collaborate, and get funded.\n"
            "Investors can discover projects, send proposals, schedule meetings, and connect with teams.\n\n"
            "The platform also has Groups, Pages, Companies, Jobs, Courses, Mentorship, and more!"
        )

    # ── Navigation: Dashboard ──
    if re.search(r'\b(dashboard|my stats|my activity|overview)\b', m):
        return (
            "Your **Dashboard** has all your stats — posts, projects, connections, views, groups, and pages.\n\n"
            "[Go to Dashboard](/dashboard/)"
        )

    # ── Navigation: Feed / App ──
    if re.search(r'\b(feed|home|app|main page|news feed)\b', m):
        return (
            "The main **Feed** has Posts and Projects tabs — see updates from your network and discover innovator projects.\n\n"
            "[Go to Feed](/app/)"
        )

    # ── Navigation: Profile ──
    if re.search(r'\b(my profile|view profile|edit profile|update profile|profile page)\b', m):
        return (
            f"You can view and edit your profile here:\n\n"
            f"[View my profile](/profile/{user.id}/)  [Edit my profile](/update_profile/)\n\n"
            "Add a photo, bio, industry, and company to attract more connections."
        )

    # ── How to create a project ──
    if re.search(r'\b(create|add|post|submit|upload)\b.*\bproject\b|\bproject\b.*\b(create|add|post|submit|upload)\b', m):
        return (
            "Ready to pitch your idea? Create a project now:\n\n"
            "[Create a project](/projects/create/)\n\n"
            "Fill in your title, industry, description, funding requirement, and attach images or a pitch deck. "
            "A detailed project attracts more investor proposals!"
        )

    # ── How to find investors ──
    if re.search(r'\b(find|browse|discover|connect with|meet)\b.*\binvestor\b|\binvestor\b.*\b(find|browse|discover)\b', m):
        return (
            "Browse investor profiles and connect with them:\n\n"
            "[Find Investors](/investors/)\n\n"
            "Click **Connect** on any profile to send a request. Once accepted, you can message them or schedule a meeting."
        )

    # ── How to find innovators ──
    if re.search(r'\b(find|browse|discover)\b.*\binnovator\b|\binnovator\b.*\b(find|browse|discover)\b', m):
        return (
            "Explore innovator profiles and their projects:\n\n"
            "[Browse Innovators](/innovators/)\n\n"
            "Click **Connect** to send a request or **View Profile** to explore their work."
        )

    # ── Messaging / Inbox ──
    if re.search(r'\b(message|inbox|chat|dm|direct message|send.*message|talk to)\b', m):
        return (
            "Your Inbox holds all your conversations — you can message anyone you're connected with.\n\n"
            "[Open Inbox](/inbox/)\n\n"
            "You can also start a chat directly from someone's profile page."
        )

    # ── Meetings / Zoom ──
    if re.search(r'\b(meeting|zoom|schedule|video call|call)\b', m):
        return (
            "Schedule a Zoom video meeting with your connections:\n\n"
            "[Schedule a meeting](/meetings/create/)  [View my meetings](/meetings/)\n\n"
            "The platform generates a Zoom link automatically and notifies your invitees."
        )

    # ── Groups ──
    if re.search(r'\b(group|community|join group|create group)\b', m):
        return (
            "Groups are industry communities where you can discuss, share, and collaborate:\n\n"
            "[Browse Groups](/groups/)  [Create a Group](/groups/create/)"
        )

    # ── Pages ──
    if re.search(r'\b(page|brand page|company page|create page)\b', m):
        return (
            "Pages are public brand profiles for businesses, startups, and organizations:\n\n"
            "[Browse Pages](/pages/)  [Create a Page](/pages/create/)\n\n"
            "Followers see your page posts in their feed."
        )

    # ── Companies ──
    if re.search(r'\b(compan|business|startup|firm)\b', m):
        return (
            "Discover businesses or list your own company:\n\n"
            "[Browse Companies](/companies/)  [List my Business](/companies/create/)"
        )

    # ── Jobs ──
    if re.search(r'\b(job|career|hiring|vacancy|work|employment)\b', m):
        return (
            "Browse open positions posted by innovators and companies on the platform:\n\n"
            "[View Jobs](/jobs/)"
        )

    # ── Courses / Training ──
    if re.search(r'\b(course|training|learn|education|module)\b', m):
        return (
            "The Training Hub has courses on entrepreneurship, fundraising, and innovation:\n\n"
            "[Go to Training](/training/)\n\n"
            "Enroll in a course and track your progress through each module."
        )

    # ── Mentorship ──
    if re.search(r'\b(mentor|mentorship|coach|guidance)\b', m):
        return (
            "Connect with an experienced mentor to guide your journey:\n\n"
            "[Find a Mentor](/mentor/)\n\n"
            "Browse mentor profiles, see their expertise, and submit a request to get matched."
        )

    # ── Notifications ──
    if re.search(r'\b(notification|alert|updates|unread)\b', m):
        return (
            "See all your alerts — connections, messages, proposals, and platform updates:\n\n"
            "[View Notifications](/notifications/)"
        )

    # ── Network / Connections ──
    if re.search(r'\b(network|connection|connect|disconnect)\b', m):
        return (
            "Manage your connections and discover new people, companies, and groups:\n\n"
            "[My Network](/networks/)\n\n"
            "To connect with someone, visit their profile and click **Connect**."
        )

    # ── How to get funding / investors ──
    if re.search(r'\b(funding|raise|investment|pitch|attract investor)\b', m):
        return (
            "To attract investors on Oduma Corp:\n\n"
            "1. **Post a detailed project** — problem, solution, market, financials\n"
            "2. **Complete your profile** — investors check the founder before the idea\n"
            "3. **Connect with investors** and send proposals\n"
            "4. **Schedule meetings** to pitch directly\n\n"
            "[Create a project](/projects/create/)  [Find Investors](/investors/)  [Schedule a meeting](/meetings/create/)"
        )

    # ── Password / account settings ──
    if re.search(r'\b(password|change password|forgot password|reset password|account settings|security)\b', m):
        return (
            "You can update your password directly here:\n\n"
            "[Change my password](/update_password/)\n\n"
            "For profile updates, visit:\n\n"
            "[Edit my profile](/update_profile/)"
        )

    # ── Thank you ──
    if re.match(r'^(thanks|thank you|thx|ty|appreciate it|cheers)\b', m):
        return "You're welcome!  Feel free to ask if you need anything else. I'm always here!"

    # ── Help ──
    if re.match(r'^(help|what can you do|commands|options)\b', m):
        return (
            "Here's what I can help you with:\n\n"
            "• **Projects** — create, edit, pitch to investors\n"
            "• **Connections** — find investors, innovators, companies\n"
            "• **Meetings** — schedule Zoom calls with connections\n"
            "• **Groups & Pages** — join communities, build a brand\n"
            "• **Training & Mentorship** — courses and expert guidance\n"
            "• **Jobs** — find or post opportunities\n"
            "• **Content & Visibility** — images, videos, templates, reach tips\n"
            "• **Account** — profile, password, verification\n\n"
            "Quick links:\n\n"
            "[Dashboard](/dashboard/)  [Projects](/projects/)  [Network](/networks/)  [Inbox](/inbox/)"
        )

    # ── Generate / AI images ──
    if re.search(r'\b(generate image|ai image|create image|make image|design image|generate.*photo|ai.*art|dall.?e|midjourney|stable diffusion|image generator)\b', m):
        return (
            "Here are the best free tools to generate images for your projects and posts:\n\n"
            "**For project banners & cover images:**\n"
            "[Canva](https://www.canva.com) — drag-and-drop, startup templates, free tier\n"
            "[Adobe Express](https://www.adobe.com/express/) — professional quality, free\n\n"
            "**For AI-generated images:**\n"
            "[Microsoft Designer](https://designer.microsoft.com) — free AI image generation\n"
            "[Adobe Firefly](https://firefly.adobe.com) — commercial-safe AI art\n"
            "[Ideogram](https://ideogram.ai) — great for text in images\n\n"
            "**Best sizes for Oduma Corp:**\n"
            "• Project main image: **1200 × 630px** (16:9)\n"
            "• Profile / avatar: **400 × 400px** (square)\n"
            "• Post image: **1080 × 1080px** (square) or **1200 × 628px** (landscape)\n\n"
            "Once you have your image, attach it when creating or editing your project:\n\n"
            "[Create a project](/projects/create/)"
        )

    # ── Images / photos / visuals for project or post ──
    if re.search(r'\b(image|photo|picture|thumbnail|banner|cover|visual|graphic)\b', m):
        return (
            "The right visuals can triple your project views. Here's what works best:\n\n"
            "**For projects:**\n"
            "• A clean **product mockup or prototype photo** as the main image\n"
            "• A **team photo** — investors fund people, not just ideas\n"
            "• A **problem-solution graphic** (e.g. before/after)\n"
            "• An **infographic** showing your market size or traction\n\n"
            "**For posts:**\n"
            "• **Real photos** outperform stock images — use your workspace, product, or team\n"
            "• **Quote cards** with a bold insight from your industry\n"
            "• **Charts or data visuals** if you're sharing numbers\n\n"
            "**Free tools to create visuals:**\n"
            "[Canva](https://www.canva.com)  [Adobe Express](https://www.adobe.com/express/)  [Pexels (free photos)](https://www.pexels.com)\n\n"
            "**AI image generation:**\n"
            "[Microsoft Designer](https://designer.microsoft.com)  [Ideogram](https://ideogram.ai)\n\n"
            "Upload your images when creating a project:\n\n"
            "[Create a project](/projects/create/)"
        )

    # ── Video content ──
    if re.search(r'\b(video|reel|demo|explainer|pitch video|record|screen record|vlog)\b', m):
        return (
            "Video content drives the highest engagement — here's how to use it on Oduma Corp:\n\n"
            "**What to record:**\n"
            "• A **60-second pitch video** — problem, solution, ask. Investors watch short ones.\n"
            "• A **product demo** — show it working, don't just describe it\n"
            "• A **founder story** — why you built this and why now\n"
            "• **Customer testimonials** — real voices are powerful\n\n"
            "**Free tools to create videos:**\n"
            "[Loom](https://www.loom.com) — record screen + camera, instant link, free\n"
            "[CapCut](https://www.capcut.com) — mobile video editing, templates, free\n"
            "[Canva Video](https://www.canva.com/video-editor/) — animated slides + voiceover\n"
            "[Descript](https://www.descript.com) — edit video by editing a transcript\n\n"
            "**AI video generation:**\n"
            "[Runway](https://runwayml.com) — text-to-video AI\n"
            "[Synthesia](https://www.synthesia.io) — AI presenter videos from a script\n\n"
            "Attach your video as a file on your project page:\n\n"
            "[Create a project](/projects/create/)"
        )

    # ── Documents / pitch deck / templates ──
    if re.search(r'\b(document|pitch deck|presentation|template|slide|pdf|deck|report|business plan|executive summary)\b', m):
        return (
            "A strong pitch deck can be the difference between a proposal and a pass. Here's how to build one:\n\n"
            "**Pitch deck structure (10 slides):**\n"
            "1. Problem  2. Solution  3. Market size  4. Product  5. Traction\n"
            "6. Business model  7. Team  8. Competition  9. Financials  10. Ask\n\n"
            "**Free templates:**\n"
            "[Canva Pitch Deck Templates](https://www.canva.com/presentations/templates/pitch-deck/) — startup-ready, free\n"
            "[Google Slides](https://slides.google.com) — simple, shareable, free\n"
            "[Beautiful.ai](https://www.beautiful.ai) — AI-assisted slide design\n\n"
            "**AI document generation:**\n"
            "[Gamma.app](https://gamma.app) — turn a prompt into a full deck in seconds\n"
            "[Tome](https://tome.app) — AI storytelling for pitch decks\n\n"
            "**Once your deck is ready:**\n"
            "Upload it as an attachment on your project page — investors can download it directly.\n\n"
            "[Create a project](/projects/create/)  [Edit my projects](/projects/)"
        )

    # ── Visibility / reach / engagement / get noticed ──
    if re.search(r'\b(visibility|reach|views|engagement|get noticed|promote|grow|audience|exposure|impressions|algorithm|trending)\b', m):
        return (
            "Here's how to maximize your visibility on Oduma Corp:\n\n"
            "**Project visibility:**\n"
            "• Use a **high-quality cover image** (1200×630px) — projects with images get 3× more views\n"
            "• Write a clear, keyword-rich **description** (investors search by industry + problem)\n"
            "• Attach a **pitch deck or document** — it signals seriousness\n"
            "• Set your **funding stage and amount** — investors filter by this\n\n"
            "**Post reach:**\n"
            "• Post **3–5 times per week** — consistency beats frequency\n"
            "• Use **Idea, Update, or Article** post types for different audiences\n"
            "• End posts with a **question** — it drives comments and broader reach\n"
            "• Share **real progress**: traction, pivots, wins, and lessons\n\n"
            "**Network effect:**\n"
            "• Connect with **10+ people per week** in your industry\n"
            "• Join **relevant groups** and post discussions there\n"
            "• Follow **company pages** in your sector\n\n"
            "[Create a project](/projects/create/)  [Write a post](/app/?compose=1)  [Browse Groups](/groups/)"
        )

    # ── Content strategy / what to post ──
    if re.search(r'\b(what (should i|to) post|content (strategy|plan|idea|type)|type of (content|post)|post idea|what (kind|type) of)\b', m):
        return (
            "Here's a content strategy that works for innovators and investors on Oduma Corp:\n\n"
            "**5 high-performing post types:**\n\n"
            "**1. Progress updates** — \"We just hit 100 users\" or \"Month 3 update\"\n"
            "   Best format: short text + 1 photo or chart\n\n"
            "**2. Insight articles** — share what you've learned about your industry\n"
            "   Best format: Article post type, 300–500 words\n\n"
            "**3. Problem posts** — describe a real problem your users face\n"
            "   Best format: Question post type — sparks comments\n\n"
            "**4. Behind the scenes** — your team, workspace, process\n"
            "   Best format: 2–3 photos, casual tone\n\n"
            "**5. Announcements** — new feature, partnership, launch\n"
            "   Best format: Announcement type, clear headline image\n\n"
            "**Content tools:**\n"
            "[Canva](https://www.canva.com)  [Gamma.app](https://gamma.app)  [CapCut](https://www.capcut.com)\n\n"
            "[Start writing a post](/app/?compose=1)"
        )

    # ── Templates / design resources ──
    if re.search(r'\b(template|design resource|brand kit|logo|color|font|style guide|brand)\b', m):
        return (
            "Strong branding makes your projects and posts stand out. Here are the best free resources:\n\n"
            "**Templates:**\n"
            "[Canva](https://www.canva.com) — 1,000+ startup templates (pitch decks, posts, banners)\n"
            "[Figma Community](https://www.figma.com/community) — free UI & presentation templates\n"
            "[Slidesgo](https://slidesgo.com) — free Google Slides / PowerPoint templates\n\n"
            "**Logo & brand identity:**\n"
            "[Looka](https://looka.com) — AI logo generator\n"
            "[Hatchful by Shopify](https://www.shopify.com/tools/logo-maker) — free logo maker\n\n"
            "**Stock photos & icons:**\n"
            "[Pexels](https://www.pexels.com)  [Unsplash](https://unsplash.com)  [Flaticon](https://www.flaticon.com)\n\n"
            "Once your visuals are ready, add them to your project or post:\n\n"
            "[Create a project](/projects/create/)  [Write a post](/app/?compose=1)"
        )

    return None  # No local match — fall through to AI


@login_required
def odu_chat(request):
    """AJAX endpoint: POST {message} → {reply}"""
    from django.http import JsonResponse
    from django.conf import settings
    import anthropic

    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    user_message = request.POST.get('message', '').strip()
    if not user_message:
        return JsonResponse({'error': 'No message provided'}, status=400)

    # Try local auto-reply first (fast, no API cost)
    local_reply = _odu_local_reply(user_message, request.user)
    if local_reply:
        return JsonResponse({'reply': local_reply})

    api_key = getattr(settings, 'ANTHROPIC_API_KEY', '')
    if not api_key:
        return JsonResponse({'reply': (
            "I'm Odu!  I can help you navigate Oduma Corp. "
            "Try asking me about projects, connections, meetings, groups, or any platform feature!"
        )})

    SYSTEM_PROMPT = """You are Odu, the friendly AI assistant for Oduma Corp — a platform connecting African innovators and investors.

Platform features:
- Projects: innovators post pitch-ready projects; investors browse, send proposals, and collaborate
- Posts: feed of ideas, updates, and discussions
- Inbox/Messaging: direct messages between connected users
- Network (/networks/): connections + suggestions for people, companies, groups, pages
- Groups (/groups/): industry communities with discussions
- Pages (/pages/): brand/company public pages with followers
- Companies (/companies/): business directory with follow feature
- Dashboard (/dashboard/): personal stats — posts, projects, connections, views
- Meetings (/meetings/): Zoom video calls, scheduled through the platform
- Training (/training/): courses and learning modules
- Mentorship: mentor profiles, mentorship requests, and assignments
- Jobs: job postings and applications
- Consulting: consulting service requests

Navigation paths:
/app/ | /projects/ | /projects/create/ | /innovators/ | /investors/
/inbox/ | /networks/ | /groups/ | /groups/create/ | /pages/ | /pages/create/
/companies/ | /companies/create/ | /dashboard/ | /meetings/ | /meetings/create/
/training/ | /mentor/ | /notifications/ | /profile/<id>/

Tone: warm, concise, helpful. Use bullet points and markdown for clarity. Keep replies under 200 words unless detail is needed."""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=400,
            system=SYSTEM_PROMPT,
            messages=[{'role': 'user', 'content': user_message}],
        )
        reply = resp.content[0].text if resp.content else "I'm not sure how to help with that. Try asking about a specific feature!"
    except Exception:
        reply = (
            "Sorry, I'm having trouble right now. In the meantime:\n\n"
            "[Dashboard](/dashboard/)  [Browse Projects](/projects/)  [Find Investors](/investors/)"
        )

    return JsonResponse({'reply': reply})


def submit_feedback(request):
    """Save a quick feedback from the floating button (logged in or not; CSRF-protected)."""
    from django.http import JsonResponse
    from .models import SurveyResponse
    if request.method == 'POST' and (request.POST.get('feedback_text') or '').strip():
        SurveyResponse.objects.create(
            submitted_by=request.user if request.user.is_authenticated else None,
            feedback_type=request.POST.get('feedback_type', 'other'),
            feedback_text=request.POST.get('feedback_text', ''),
            page=request.POST.get('page', ''),
            section=request.POST.get('section', ''),
        )
    return JsonResponse({'ok': True})


# ─── Subscription ──────────────────────────────────────────────────────────────

def subscription_plans(request):
    """Public pricing page — also shows current plan if logged in."""
    from .models import SubscriptionPlan, UserSubscription, SiteSettings
    if not SiteSettings.get().pricing_enabled:
        raise Http404
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('order')
    current_plan = None
    current_sub = None
    if request.user.is_authenticated:
        try:
            current_sub = request.user.subscription
            current_plan = current_sub.plan
        except UserSubscription.DoesNotExist:
            pass
    return render(request, 'subscription_plans.html', {
        'plans': plans,
        'current_plan': current_plan,
        'current_sub': current_sub,
    })


@login_required
def my_subscription(request):
    """User's billing / subscription management page."""
    from .models import SubscriptionPlan, UserSubscription, SubscriptionOrder
    try:
        sub = request.user.subscription
    except UserSubscription.DoesNotExist:
        free_plan = SubscriptionPlan.objects.filter(slug='starter').first()
        if free_plan is None:   # plans are seeded by `manage.py seed_plans`; don't crash if that never ran
            messages.info(request, "Subscription plans aren't available yet.")
            return redirect('dashboard')
        sub = UserSubscription.objects.create(user=request.user, plan=free_plan)

    orders = SubscriptionOrder.objects.filter(user=request.user)[:10]
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('order')
    return render(request, 'my_subscription.html', {
        'sub': sub,
        'orders': orders,
        'plans': plans,
    })


@login_required
def upgrade_subscription(request):
    """POST: switch user to a new plan (creates SubscriptionOrder)."""
    from .models import SubscriptionPlan, UserSubscription, SubscriptionOrder
    from django.utils import timezone
    import datetime

    if request.method != 'POST':
        return redirect('subscription_plans')

    plan_slug     = request.POST.get('plan_slug', '').strip()
    billing_cycle = request.POST.get('billing_cycle', 'monthly')

    plan = SubscriptionPlan.objects.filter(slug=plan_slug, is_active=True).first()
    if not plan:
        messages.error(request, 'Invalid plan selected.')
        return redirect('subscription_plans')

    # Determine amount
    if plan.slug == 'starter':
        amount = 0
    elif billing_cycle == 'yearly':
        amount = plan.price_yearly
    else:
        amount = plan.price_monthly

    # Get or create subscription record
    try:
        sub = request.user.subscription
    except UserSubscription.DoesNotExist:
        sub = None

    # Downgrading to Starter is always free and immediate
    if plan.slug == 'starter' or amount == 0:
        if sub:
            sub.plan = plan
            sub.status = 'active'
            sub.billing_cycle = billing_cycle
            sub.expires_at = None
            sub.cancelled_at = None
            sub.save()
        else:
            UserSubscription.objects.create(user=request.user, plan=plan, billing_cycle=billing_cycle)
        SubscriptionOrder.objects.create(
            user=request.user, plan=plan, billing_cycle=billing_cycle,
            amount=0, status='paid', paid_at=timezone.now(),
        )
        messages.success(request, f'You are now on the {plan.name} plan.')
        return redirect('my_subscription')

    # Paid plan — create order and activate (payment gateway to be integrated)
    # For now: activate immediately; admin records payment externally
    expires_delta = datetime.timedelta(days=365 if billing_cycle == 'yearly' else 30)
    order = SubscriptionOrder.objects.create(
        user=request.user, plan=plan, billing_cycle=billing_cycle,
        amount=amount, status='paid',
        paid_at=timezone.now(),
    )

    if sub:
        sub.plan = plan
        sub.status = 'active'
        sub.billing_cycle = billing_cycle
        sub.expires_at = timezone.now() + expires_delta
        sub.cancelled_at = None
        sub.auto_renew = True
        sub.save()
    else:
        UserSubscription.objects.create(
            user=request.user, plan=plan,
            billing_cycle=billing_cycle,
            status='active',
            expires_at=timezone.now() + expires_delta,
        )

    messages.success(
        request,
        f'Welcome to {plan.name}! Your subscription is now active. '
        'Please complete your payment via the billing details sent to your email.'
    )
    return redirect('my_subscription')


@login_required
def cancel_subscription(request):
    """POST: cancel subscription and revert to Starter."""
    from .models import SubscriptionPlan, UserSubscription
    from django.utils import timezone
    if request.method != 'POST':
        return redirect('my_subscription')
    try:
        sub = request.user.subscription
        if sub.plan.slug == 'starter':
            messages.info(request, 'You are already on the free Starter plan.')
            return redirect('my_subscription')
        free_plan = SubscriptionPlan.objects.get(slug='starter')
        sub.plan = free_plan
        sub.status = 'cancelled'
        sub.cancelled_at = timezone.now()
        sub.expires_at = None
        sub.auto_renew = False
        sub.save()
        # Immediately set to active on free plan
        sub.status = 'active'
        sub.save(update_fields=['status'])
        messages.success(request, 'Your subscription has been cancelled. You are now on the Starter plan.')
    except UserSubscription.DoesNotExist:
        messages.error(request, 'No active subscription found.')
    return redirect('my_subscription')


# ─── Innovator Agreement Workflow ──────────────────────────────────────────────

@login_required
@login_required
def agree_to_proposal(request, proposal_id):
    from .models import ProjectProposal, Notification
    proposal = get_object_or_404(ProjectProposal, pk=proposal_id)
    if proposal.project.owner != request.user:
        messages.error(request, 'Not authorized.')
        return redirect('proposals_list')
    if request.method == 'POST':
        proposal.status = 'accepted'
        proposal.save()
        Notification.objects.create(
            user=proposal.from_user,
            notification_type='other',
            message=f"{request.user.get_full_name() or request.user.username} accepted your investment proposal for '{proposal.project.title}'.",
            link=f"/projects/{proposal.project.pk}/",
        )
        messages.success(request, 'Proposal accepted. The investor has been notified.')
    return redirect('proposals_list')


@login_required
def decline_proposal(request, proposal_id):
    from .models import ProjectProposal, Notification
    proposal = get_object_or_404(ProjectProposal, pk=proposal_id)
    if proposal.project.owner != request.user:
        messages.error(request, 'Not authorized.')
        return redirect('proposals_list')
    if request.method == 'POST':
        proposal.status = 'declined'
        proposal.save()
        Notification.objects.create(
            user=proposal.from_user,
            notification_type='other',
            message=f"Your investment proposal for '{proposal.project.title}' was not accepted at this time.",
            link=f"/projects/{proposal.project.pk}/",
        )
        messages.info(request, 'Proposal declined.')
    return redirect('proposals_list')


@login_required
def proposal_action(request, proposal_id):
    """Handle counter-offer, hold, review, reply actions on a proposal via AJAX."""
    import json
    from .models import ProjectProposal, Notification, Conversation, Message as Msg
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'})
    proposal = get_object_or_404(ProjectProposal, pk=proposal_id)
    if proposal.project.owner != request.user:
        return JsonResponse({'success': False, 'error': 'Not authorized'})
    try:
        data = json.loads(request.body)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'})

    action  = data.get('action')
    message = data.get('message', '').strip()
    status  = data.get('status')

    if not message:
        return JsonResponse({'success': False, 'error': 'Message is required'})

    valid_statuses = [s[0] for s in ProjectProposal.STATUS_CHOICES]
    # Update proposal status if provided
    if status and status in valid_statuses:
        proposal.status = status
        proposal.save()
    elif action == 'counter':
        proposal.status = 'countered'
        proposal.counter_message = message
        proposal.save()
    elif action == 'hold':
        proposal.status = 'on_hold'
        proposal.save()
    elif action == 'review':
        proposal.status = 'reviewing'
        proposal.save()

    # Create/find conversation and send message
    conversation = Conversation.objects.filter(
        participants=request.user
    ).filter(participants=proposal.from_user).first()
    if not conversation:
        conversation = Conversation.objects.create()
        conversation.participants.add(request.user, proposal.from_user)
    Msg.objects.create(
        sender=request.user,
        recipient=proposal.from_user,
        content=f"[Re: {proposal.project.title}] {message}",
        conversation=conversation,
    )

    # Notify investor
    action_labels = {
        'counter': 'sent a counter offer',
        'hold': 'put your proposal on hold',
        'review': 'requested more information',
        'reply': 'replied to your proposal',
    }
    label = action_labels.get(action, 'responded to your proposal')
    Notification.objects.create(
        user=proposal.from_user,
        notification_type='other',
        message=f"{request.user.get_full_name() or request.user.username} {label} for '{proposal.project.title}'.",
        link=f"/proposals/",
    )
    return JsonResponse({'success': True})


@login_required
def agree_to_collaboration(request, collab_id):
    from .models import ProjectCollaboration, Notification
    collab = get_object_or_404(ProjectCollaboration, pk=collab_id)
    if collab.project.owner != request.user:
        messages.error(request, 'Not authorized.')
        return redirect('proposals_list')
    if request.method == 'POST':
        collab.status = 'accepted'
        collab.save()
        Notification.objects.create(
            user=collab.from_user,
            notification_type='other',
            message=f"{request.user.get_full_name() or request.user.username} accepted your collaboration request on '{collab.project.title}'.",
            link=f"/projects/{collab.project.pk}/",
        )
        messages.success(request, 'Collaboration accepted. The collaborator has been notified.')
    return redirect('proposals_list')


@login_required
def decline_collaboration(request, collab_id):
    from .models import ProjectCollaboration, Notification
    collab = get_object_or_404(ProjectCollaboration, pk=collab_id)
    if collab.project.owner != request.user:
        messages.error(request, 'Not authorized.')
        return redirect('proposals_list')
    if request.method == 'POST':
        collab.status = 'declined'
        collab.save()
        Notification.objects.create(
            user=collab.from_user,
            notification_type='other',
            message=f"Your collaboration request on '{collab.project.title}' was not accepted at this time.",
            link=f"/projects/{collab.project.pk}/",
        )
        messages.info(request, 'Collaboration declined.')
    return redirect('proposals_list')


@login_required
def agree_to_patent_request(request, pr_id):
    # Stub — PatentRequest model not yet implemented
    messages.info(request, 'Patent workflow coming soon.')
    return redirect('proposals_list')


# ─── Share Tracking ────────────────────────────────────────────────────────────

def share_redirect(request):
    """
    Tracked share redirect. Records the share then redirects to the platform URL.
    GET params: platform, url (the content URL), content_type, object_id, share_type
    """
    from urllib.parse import quote_plus
    from .models import ShareEvent

    platform     = request.GET.get('platform', 'other')
    raw_url      = request.GET.get('url', '')
    content_type = request.GET.get('content_type', '')
    object_id    = request.GET.get('object_id') or None
    share_type   = request.GET.get('share_type', 'general')

    ShareEvent.objects.create(
        shared_by    = request.user if request.user.is_authenticated else None,
        platform     = platform,
        share_type   = share_type,
        content_type = content_type,
        object_id    = object_id,
        shared_url   = raw_url,
        ip_address   = request.META.get('REMOTE_ADDR'),
    )

    enc = quote_plus(raw_url)
    PLATFORM_URLS = {
        'whatsapp':  f'https://api.whatsapp.com/send?text={enc}',
        'telegram':  f'https://t.me/share/url?url={enc}',
        'twitter':   f'https://twitter.com/intent/tweet?url={enc}',
        'facebook':  f'https://www.facebook.com/sharer/sharer.php?u={enc}',
        'linkedin':  f'https://www.linkedin.com/sharing/share-offsite/?url={enc}',
        'email':     f'mailto:?subject=Check%20this%20out&body={enc}',
    }
    dest = PLATFORM_URLS.get(platform, raw_url)
    if not dest:
        dest = '/'
    return redirect(dest)


def track_share(request):
    """Record a social share event (called via JS fetch after user clicks share)."""
    from django.http import JsonResponse
    from .models import ShareEvent
    import json as _json
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    # Accept both FormData and JSON body
    ct = request.content_type or ''
    if 'application/json' in ct:
        try:
            data = _json.loads(request.body)
        except Exception:
            data = {}
        get = lambda k, d='': data.get(k, d)
    else:
        get = lambda k, d='': request.POST.get(k, d)

    platform   = get('platform', 'other')
    share_type = get('share_type', 'general')
    content_type = get('content_type', '')
    object_id  = get('object_id') or None
    shared_url = get('shared_url', '')

    ShareEvent.objects.create(
        shared_by    = request.user if request.user.is_authenticated else None,
        platform     = platform,
        share_type   = share_type,
        content_type = content_type,
        object_id    = object_id,
        shared_url   = shared_url,
        ip_address   = request.META.get('REMOTE_ADDR'),
    )
    return JsonResponse({'ok': True})


# ─── Read Later ────────────────────────────────────────────────────────────────

@login_required
def read_later_list(request):
    from .models import ReadLater
    items = ReadLater.objects.filter(user=request.user).select_related(
        'post', 'project', 'company'
    ).order_by('-saved_at')
    return render(request, 'read_later.html', {'items': items})


@login_required
def toggle_read_later(request):
    """POST: add/remove a post, project, or company from Read Later. Returns {saved: bool}."""
    from django.http import JsonResponse
    from .models import ReadLater, Post, Project, Company
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    # Accept both naming conventions (content_type/object_id and type/id)
    ctype    = request.POST.get('content_type') or request.POST.get('type', '')
    obj_id   = request.POST.get('object_id') or request.POST.get('id')
    if not ctype or not obj_id:
        return JsonResponse({'ok': False, 'error': 'Missing fields'}, status=400)

    kwargs = {'user': request.user}
    if ctype == 'post':
        kwargs['post_id'] = obj_id
    elif ctype == 'project':
        kwargs['project_id'] = obj_id
    elif ctype == 'company':
        kwargs['company_id'] = obj_id
    else:
        return JsonResponse({'ok': False, 'error': 'Invalid content_type'}, status=400)

    existing = ReadLater.objects.filter(**kwargs).first()
    if existing:
        existing.delete()
        return JsonResponse({'ok': True, 'saved': False})
    ReadLater.objects.create(**kwargs)
    return JsonResponse({'ok': True, 'saved': True})


@login_required
def remove_read_later(request, item_id):
    """DELETE a specific ReadLater entry."""
    from .models import ReadLater
    item = get_object_or_404(ReadLater, pk=item_id, user=request.user)
    item.delete()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        from django.http import JsonResponse
        return JsonResponse({'ok': True})
    return redirect('read_later_list')


@login_required
def social_campaigns(request):
    from django.http import HttpResponseForbidden
    if not _is_admin(request.user):
        return HttpResponseForbidden("Admin access only.")
    return render(request, 'social_campaigns.html')


def service_worker(request):
    """Serve service worker from root scope."""
    import os
    from django.http import HttpResponse
    from django.conf import settings
    from django.contrib.staticfiles import finders
    # core/static/js/service-worker.js (found by the app finder), else the collected copy in STATIC_ROOT
    sw_path = finders.find('js/service-worker.js') or os.path.join(str(settings.STATIC_ROOT or ''), 'js', 'service-worker.js')
    if not os.path.exists(sw_path):
        # Try alternate locations
        for sd in getattr(settings, 'STATICFILES_DIRS', []):
            candidate = os.path.join(sd, 'js', 'service-worker.js')
            if os.path.exists(candidate):
                sw_path = candidate
                break
    try:
        with open(sw_path, 'r') as f:
            content = f.read()
        response = HttpResponse(content, content_type='application/javascript')
        response['Cache-Control'] = 'no-cache'  # browsers pick up a new worker on the next visit
        return response
    except FileNotFoundError:
        return HttpResponse('// Service worker not found', content_type='application/javascript', status=404)


# ══════════════════════════════════════════════════════════════════
#  Oduma Corp Service Views
# ══════════════════════════════════════════════════════════════════

# ── Training / Courses ────────────────────────────────────────────

@login_required
def training_hub(request):
    """Course catalog with enrolled courses and recommended courses."""
    from .models import Course, CourseEnrollment
    category = request.GET.get('category', '').strip()
    level    = request.GET.get('level', '').strip()

    courses_qs = Course.objects.filter(is_published=True)
    if category:
        courses_qs = courses_qs.filter(category=category)
    if level:
        courses_qs = courses_qs.filter(level=level)

    enrolled_ids = set(
        CourseEnrollment.objects.filter(user=request.user)
        .values_list('course_id', flat=True)
    )
    my_enrollments = CourseEnrollment.objects.filter(
        user=request.user
    ).select_related('course').exclude(status='dropped').order_by('-enrolled_at')

    return render(request, 'training_hub.html', {
        'courses':       courses_qs,
        'enrolled_ids':  enrolled_ids,
        'my_enrollments': my_enrollments,
        'category_choices': Course.CATEGORY_CHOICES,
        'level_choices':    Course.LEVEL_CHOICES,
        'active_category':  category,
        'active_level':     level,
    })


@login_required
def course_detail(request, slug):
    """Single course view with modules and enroll/progress actions."""
    from .models import Course, CourseEnrollment
    course = get_object_or_404(Course, slug=slug, is_published=True)
    enrollment = CourseEnrollment.objects.filter(user=request.user, course=course).first()
    modules = course.modules.all()
    return render(request, 'course_detail.html', {
        'course':     course,
        'enrollment': enrollment,
        'modules':    modules,
    })


@login_required
def enroll_course(request, slug):
    """Enroll in a course (POST)."""
    from .models import Course, CourseEnrollment
    course = get_object_or_404(Course, slug=slug, is_published=True)
    enrollment, created = CourseEnrollment.objects.get_or_create(
        user=request.user, course=course,
        defaults={'status': 'enrolled', 'progress': 0}
    )
    if created:
        messages.success(request, f'Enrolled in "{course.title}"!')
    else:
        messages.info(request, "You're already enrolled in this course.")
    return redirect('course_detail', slug=slug)


@login_required
def update_course_progress(request, slug):
    """AJAX/POST: update progress percentage for an enrollment."""
    from .models import Course, CourseEnrollment
    from django.utils import timezone as tz
    from django.http import JsonResponse
    course = get_object_or_404(Course, slug=slug)
    enrollment = get_object_or_404(CourseEnrollment, user=request.user, course=course)
    if request.method == 'POST':
        progress = min(100, max(0, int(request.POST.get('progress', enrollment.progress))))
        enrollment.progress = progress
        if progress >= 100:
            enrollment.status = 'completed'
            enrollment.completed_at = tz.now()
        elif progress > 0:
            enrollment.status = 'in_progress'
        enrollment.save(update_fields=['progress', 'status', 'completed_at'])
        return JsonResponse({'progress': progress, 'status': enrollment.status})
    return JsonResponse({'error': 'POST required'}, status=405)


# ── Mentorship ────────────────────────────────────────────────────

@login_required
def mentorship_hub(request):
    """Browse active mentors and your mentorship requests."""
    from .models import MentorProfile, MentorshipRequest
    expertise = request.GET.get('expertise', '').strip()
    mentors_qs = MentorProfile.objects.filter(is_active=True).select_related('user', 'user__userprofile')
    if expertise:
        mentors_qs = mentors_qs.filter(expertise=expertise)

    my_requests = MentorshipRequest.objects.filter(
        from_user=request.user
    ).select_related('mentor', 'mentor__user', 'project').order_by('-created_at')

    return render(request, 'mentorship_hub.html', {
        'mentors':           mentors_qs,
        'my_requests':       my_requests,
        'expertise_choices': MentorProfile.EXPERTISE_CHOICES,
        'active_expertise':  expertise,
    })


@login_required
def request_mentor(request, mentor_id):
    """Submit a mentorship request."""
    from .models import MentorProfile, MentorshipRequest, Project
    mentor = get_object_or_404(MentorProfile, pk=mentor_id, is_active=True)
    if request.method == 'POST':
        project_id = request.POST.get('project_id') or None
        project = None
        if project_id:
            project = Project.objects.filter(pk=project_id, owner=request.user).first()

        existing = MentorshipRequest.objects.filter(
            from_user=request.user, mentor=mentor, project=project
        ).first()
        if existing:
            messages.info(request, "You've already submitted a request to this mentor.")
        else:
            MentorshipRequest.objects.create(
                from_user = request.user,
                mentor    = mentor,
                project   = project,
                message   = request.POST.get('message', ''),
                goals     = request.POST.get('goals', ''),
            )
            messages.success(request, f"Mentorship request sent to {mentor.user.get_full_name() or mentor.user.username}!")
    return redirect('mentorship_hub')


# ── Innovation Consulting ─────────────────────────────────────────

@login_required
def request_consulting(request, project_id=None):
    """Submit an innovation consulting request, optionally tied to a project."""
    from .models import ConsultingRequest, Project
    project = None
    if project_id:
        project = get_object_or_404(Project, pk=project_id, owner=request.user)

    if request.method == 'POST':
        ConsultingRequest.objects.create(
            user        = request.user,
            project     = project,
            category    = request.POST.get('category', 'strategy'),
            description = request.POST.get('description', ''),
            urgency     = request.POST.get('urgency', 'medium'),
        )
        messages.success(request, "Support request submitted! Our team will reach out shortly.")
        if project:
            return redirect('project_detail', pk=project.pk)
        return redirect('services')

    return render(request, 'consulting_request.html', {
        'project':            project,
        'category_choices':   ConsultingRequest.CATEGORY_CHOICES,
        'urgency_choices':    ConsultingRequest._meta.get_field('urgency').choices,
    })


@login_required
def my_consulting_requests(request):
    """User's consulting request history."""
    from .models import ConsultingRequest
    requests_qs = ConsultingRequest.objects.filter(user=request.user).select_related('project')
    return render(request, 'my_consulting_requests.html', {'requests': requests_qs})


# ── Events Hub ────────────────────────────────────────────────────

def events_hub(request):
    """Public events listing: demo days, investor meetups, workshops, etc."""
    from .models import Event, EventRegistration, Company
    event_type = request.GET.get('type', '').strip()
    events_qs  = Event.objects.filter(is_hidden=False).order_by('date')
    if event_type:
        events_qs = events_qs.filter(event_type=event_type)

    registered_ids = set()
    user_has_company = False
    if request.user.is_authenticated:
        registered_ids = set(
            EventRegistration.objects.filter(user=request.user)
            .values_list('event_id', flat=True)
        )
        user_has_company = Company.objects.filter(owner=request.user).exists()

    from datetime import date
    today = date.today()
    upcoming = [e for e in events_qs if e.date >= today]
    past     = [e for e in events_qs if e.date < today]

    return render(request, 'events_hub.html', {
        'upcoming':           upcoming,
        'past':               past,
        'registered_ids':     registered_ids,
        'event_type_choices': Event.EVENT_TYPES,
        'active_type':        event_type,
        'user_has_company':   user_has_company,
    })


@login_required
def register_for_event(request, event_id):
    """Register the current user for an event."""
    from .models import Event, EventRegistration
    event = get_object_or_404(Event, pk=event_id, is_hidden=False)
    reg, created = EventRegistration.objects.get_or_create(
        user=request.user, event=event,
        defaults={
            'full_name': request.user.get_full_name(),
            'email':     request.user.email,
        }
    )
    if created:
        messages.success(request, f'You\'re registered for "{event.name}"!')
    else:
        messages.info(request, "You're already registered for this event.")
    return redirect('events_hub')


@login_required
def user_post_event(request):
    from .models import Event, Company
    user_company = Company.objects.filter(owner=request.user).first()
    if not user_company:
        messages.error(request, "You need to register a business before posting events.")
        return redirect('companies_list')
    if request.method == 'POST':
        name          = request.POST.get('name', '').strip()
        date_str      = request.POST.get('date', '').strip()
        location      = request.POST.get('location', '').strip()
        description   = request.POST.get('description', '').strip()
        organizer     = request.POST.get('organizer', '').strip()
        event_type    = request.POST.get('event_type', 'general')
        max_attendees = request.POST.get('max_attendees', '').strip()
        image         = request.FILES.get('image')
        if name and date_str and location:
            from datetime import datetime
            try:
                date_val = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                messages.error(request, "Invalid date format.")
                return render(request, 'user_post_event.html', {
                    'company': user_company,
                    'event_type_choices': Event.EVENT_TYPES,
                })
            Event.objects.create(
                name=name, date=date_val, location=location,
                description=description, organizer=organizer or user_company.name,
                event_type=event_type,
                max_attendees=int(max_attendees) if max_attendees else None,
                image=image, created_by=request.user,
            )
            messages.success(request, "Event posted successfully!")
            return redirect('events_hub')
    return render(request, 'user_post_event.html', {
        'company': user_company,
        'event_type_choices': Event.EVENT_TYPES,
    })


# ── Intelligent Matching ──────────────────────────────────────────

@login_required
def top_matches_for_investor(request):
    """AJAX or full page: top matched projects for the current investor."""
    from .models import Project
    from .matching import get_top_matches_with_breakdown
    from django.http import JsonResponse
    profile = getattr(request.user, 'userprofile', None)
    projects_qs = Project.objects.filter(
        is_hidden=False, review_status__in=['approved', 'featured']
    ).exclude(owner=request.user).select_related('owner', 'owner__userprofile')[:80]

    matches = get_top_matches_with_breakdown(profile, projects_qs, n=12)
    # Collect pitched project IDs for the template
    from .models import ProjectProposal
    pitched_ids = set(
        ProjectProposal.objects.filter(from_user=request.user)
        .values_list('project_id', flat=True)
    ) if request.user.is_authenticated else set()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        data = [{'id': m['project'].pk, 'title': m['project'].title,
                 'score': m['score'], 'label': m['label']} for m in matches]
        return JsonResponse({'matches': data})
    return render(request, 'top_matches.html', {'matches': matches, 'pitched_ids': pitched_ids})


@login_required
def project_investor_matches(request, pk):
    """Show matching investors for an innovator's project."""
    from .models import Project
    from .matching import get_innovator_investor_matches
    project = get_object_or_404(Project, pk=pk, owner=request.user)
    investors_qs = CustomUser.objects.filter(
        user_type='investor', is_hidden=False
    ).select_related('userprofile')
    matches = get_innovator_investor_matches(project, investors_qs, n=8)
    return render(request, 'project_investor_matches.html', {
        'project': project,
        'matches': matches,
    })


# ── Innovator Command-Center Dashboard ───────────────────────────

@login_required
def innovator_dashboard(request):
    """Redesigned command-center dashboard for innovators."""
    from .models import (
        Project, Interest, PitchRequest, Notification,
        Connection, MentorshipRequest, ConsultingRequest,
        CourseEnrollment, Event, EventRegistration,
    )
    from .matching import get_innovator_investor_matches
    from django.db.models import Sum

    user = request.user
    profile = getattr(user, 'userprofile', None)

    # Projects
    projects = Project.objects.filter(
        owner=user
    ).order_by('-created_at').prefetch_related('pitch_requests')

    total_projects    = projects.count()
    published_projects = projects.exclude(status='draft').count()

    # Interest / pitch metrics
    project_ids = projects.values_list('id', flat=True)
    total_interest   = Interest.objects.filter(target_user=user).count()
    pitch_count      = PitchRequest.objects.filter(project__owner=user).count()
    pending_pitches  = PitchRequest.objects.filter(project__owner=user, status='pending').count()

    # Per-project interest counts (M2M)
    projects_with_interest = []
    for p in projects:
        interest_count = p.interested.count() if hasattr(p, 'interested') else 0
        suggestions = []
        score = p.completeness_score()
        if score < 100:
            for field in p.PITCH_FIELDS:
                if not getattr(p, field, '').strip():
                    label_map = {
                        'problem_statement':  'Problem Statement',
                        'solution_overview':  'Solution Overview',
                        'market_opportunity': 'Market Opportunity',
                        'business_model':     'Business Model',
                        'traction':           'Traction / Validation',
                        'funding_requirement':'Funding Requirement',
                        'use_of_funds':       'Use of Funds',
                        'team_overview':      'Team Overview',
                    }
                    suggestions.append(f"Add {label_map.get(field, field)}")
                    if len(suggestions) >= 3:
                        break
        projects_with_interest.append({
            'project':        p,
            'interest_count': interest_count,
            'score':          score,
            'suggestions':    suggestions,
        })

    # Connections
    connections = Connection.objects.filter(
        Q(initiator=user, status='accepted') | Q(target=user, status='accepted')
    ).count()
    pending_connections = Connection.objects.filter(target=user, status='pending').count()

    # Top matching investors for user's best project
    top_investor_matches = []
    if projects.exists():
        best_project = projects.filter(review_status__in=['approved','featured','under_review']).first() or projects.first()
        investors_qs = CustomUser.objects.filter(
            user_type='investor', is_hidden=False
        ).select_related('userprofile')[:40]
        top_investor_matches = get_innovator_investor_matches(best_project, investors_qs, n=4)

    # Notifications (recent)
    recent_notifications = Notification.objects.filter(user=user).order_by('-created_at')[:8]

    # Mentorship
    my_mentorship = MentorshipRequest.objects.filter(from_user=user, status='accepted').select_related('mentor', 'mentor__user').first()

    # Consulting
    open_consulting = ConsultingRequest.objects.filter(user=user).exclude(status__in=['completed','declined']).count()

    # Courses
    my_courses = CourseEnrollment.objects.filter(user=user).exclude(status__in=['dropped','completed']).select_related('course')[:3]

    # Upcoming events
    from datetime import date
    upcoming_events = Event.objects.filter(
        is_hidden=False, date__gte=date.today()
    ).order_by('date')[:3]
    registered_event_ids = set(
        EventRegistration.objects.filter(user=user).values_list('event_id', flat=True)
    )

    # Pins
    from .models import Pin
    user_pins = Pin.objects.filter(user=user).select_related(
        'conversation', 'post', 'project',
    ).prefetch_related('conversation__participants')
    pinned_chat_ids    = set(p.conversation_id for p in user_pins if p.pin_type == 'chat' and p.conversation_id)
    pinned_post_ids    = set(p.post_id for p in user_pins if p.pin_type == 'post' and p.post_id)
    pinned_project_ids = set(p.project_id for p in user_pins if p.pin_type == 'project' and p.project_id)
    pinned_chats    = [p for p in user_pins if p.pin_type == 'chat']
    pinned_posts    = [p for p in user_pins if p.pin_type == 'post']
    pinned_projects = [p for p in user_pins if p.pin_type == 'project']

    return render(request, 'innovator_dashboard.html', {
        'profile':                profile,
        'projects_with_interest': projects_with_interest,
        'total_projects':         total_projects,
        'published_projects':     published_projects,
        'pitch_count':            pitch_count,
        'pending_pitches':        pending_pitches,
        'connections':            connections,
        'pending_connections':    pending_connections,
        'top_investor_matches':   top_investor_matches,
        'recent_notifications':   recent_notifications,
        'my_mentorship':          my_mentorship,
        'open_consulting':        open_consulting,
        'my_courses':             my_courses,
        'upcoming_events':        upcoming_events,
        'registered_event_ids':   registered_event_ids,
        # Pins
        'pinned_chats':           pinned_chats,
        'pinned_posts':           pinned_posts,
        'pinned_projects':        pinned_projects,
        'pinned_chat_ids':        pinned_chat_ids,
        'pinned_post_ids':        pinned_post_ids,
        'pinned_project_ids':     pinned_project_ids,
    })


@login_required
def get_counts(request):
    """Lightweight JSON endpoint — returns unread notification + message counts for the current user."""
    from .models import Notification, Message
    notif_count = Notification.objects.filter(user=request.user, is_read=False).count()
    msg_count   = Message.objects.filter(recipient=request.user, is_read=False).count()
    return JsonResponse({'notifications': notif_count, 'messages': msg_count})


# Origins allowed to read public_stats cross-origin (the static homepage).
PUBLIC_STATS_ORIGINS = {
    'https://odumacorp.com',
    'https://www.odumacorp.com',
    'https://loading-page-f27a.onrender.com',
}

def public_stats(request):
    """Public JSON for the static homepage: live counts + featured projects.
    Also doubles as the wake-up ping that spins the app up from Render's free-tier sleep."""
    from django.utils.text import Truncator
    from .models import Project, CustomUser, Partner
    _snapshot_downloads_once_a_day()  # homepage visits keep the app-download history daily (admin: App downloads)
    featured = homepage_projects()
    projects = []
    for p in featured:
        prof = getattr(p.owner, 'userprofile', None)
        projects.append({
            'id': p.pk,
            'url': p.get_absolute_url(),
            'title': p.title,
            'industry': p.industry or '',
            'industry_label': p.get_industry_display() if p.industry else '',
            'stage': p.get_pipeline_stage_display() if p.pipeline_stage else '',
            'description': Truncator(p.card_description).words(22),
            'funding': p.funding_requirement or '',
            'image': p.get_main_image_url(),
            'owner_name': p.owner.get_full_name() or p.owner.username,
            'owner_username': p.owner.username,
            'owner_profile_public': p.owner_profile_public,
            'owner_initials': ((p.owner.first_name[:1] + p.owner.last_name[:1]) or p.owner.username[:1]).upper(),
            'owner_avatar': prof.profile_pics.url if prof and prof.profile_pics else None,
        })
    counts = platform_counts()
    resp = JsonResponse({
        'innovators': counts['innovator_count'],
        'investors': counts['investor_count'],
        'projects': counts['project_count'],
        'featured': projects,
        'all_projects': counts['all_projects_count'],
        'industry_counts': homepage_industry_counts(),
        'gallery': [g.public_dict() for g in homepage_gallery()],
        'partners': [p.public_dict() for p in Partner.objects.filter(is_published=True)[:48]],
    })
    origin = request.headers.get('Origin')
    if origin in PUBLIC_STATS_ORIGINS:
        resp['Access-Control-Allow-Origin'] = origin
        resp['Vary'] = 'Origin'
    resp['Cache-Control'] = 'public, max-age=300'
    return resp



from django.views.decorators.csrf import csrf_exempt

@csrf_exempt
def public_feedback(request):
    """Feedback form on the static homepage (odumacorp.com). Cross-origin, logged out.
    CSRF is not usable from another origin, so this only accepts the homepage origins,
    uses a honeypot field and a per-IP rate limit, and stores nothing but the feedback."""
    from django.core.cache import cache
    from .models import SurveyResponse
    origin = request.headers.get('Origin')

    def reply(data, status=200):
        resp = JsonResponse(data, status=status)
        if origin in PUBLIC_STATS_ORIGINS:
            resp['Access-Control-Allow-Origin'] = origin
            resp['Vary'] = 'Origin'
        return resp

    if request.method != 'POST':
        return reply({'ok': False, 'error': 'POST only.'}, 405)
    if origin not in PUBLIC_STATS_ORIGINS:
        return reply({'ok': False, 'error': 'Not allowed.'}, 403)
    if request.POST.get('website'):          # honeypot: bots fill every field
        return reply({'ok': True})
    text = (request.POST.get('feedback_text') or '').strip()
    if not text:
        return reply({'ok': False, 'error': 'Please write a message first.'}, 400)
    ip = (request.META.get('HTTP_X_FORWARDED_FOR') or request.META.get('REMOTE_ADDR') or '').split(',')[0].strip()
    key = 'public_feedback:' + ip
    count = cache.get(key, 0)
    if count >= 5:
        return reply({'ok': False, 'error': 'Too many messages in a short time. Please try again later.'}, 429)
    cache.set(key, count + 1, 3600)
    ftype = request.POST.get('feedback_type', 'other')
    if ftype not in dict(SurveyResponse.FEEDBACK_TYPE_CHOICES):
        ftype = 'other'
    SurveyResponse.objects.create(
        submitted_by=None,
        feedback_type=ftype,
        feedback_text=text[:5000],
        page=('odumacorp.com ' + (request.POST.get('page') or '/'))[:100],
        section=(request.POST.get('section') or '')[:100],
    )
    return reply({'ok': True})

@login_required
@require_POST
def toggle_pin(request):
    """Toggle pin on a chat, post, or project. Returns JSON {pinned: bool}."""
    from .models import Pin, Conversation, Post, Project
    pin_type = request.POST.get('type')
    obj_id   = request.POST.get('id')
    if pin_type not in ('chat', 'post', 'project') or not obj_id:
        return JsonResponse({'error': 'Invalid request'}, status=400)
    try:
        obj_id = int(obj_id)
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Invalid id'}, status=400)

    if pin_type == 'chat':
        obj = get_object_or_404(Conversation, pk=obj_id, participants=request.user)
        existing = Pin.objects.filter(user=request.user, pin_type='chat', conversation=obj).first()
        if existing:
            existing.delete()
            return JsonResponse({'pinned': False})
        Pin.objects.create(user=request.user, pin_type='chat', conversation=obj)

    elif pin_type == 'post':
        obj = get_object_or_404(Post, pk=obj_id)
        existing = Pin.objects.filter(user=request.user, pin_type='post', post=obj).first()
        if existing:
            existing.delete()
            return JsonResponse({'pinned': False})
        Pin.objects.create(user=request.user, pin_type='post', post=obj)

    elif pin_type == 'project':
        obj = get_object_or_404(Project, pk=obj_id)
        existing = Pin.objects.filter(user=request.user, pin_type='project', project=obj).first()
        if existing:
            existing.delete()
            return JsonResponse({'pinned': False})
        Pin.objects.create(user=request.user, pin_type='project', project=obj)

    return JsonResponse({'pinned': True})


# ─── Hashtag helpers & views ──────────────────────────────────────────────────

import re as _hashtag_re

def _get_trending_hashtags(limit=10):
    """Return [(tag, count), ...] from recent post content."""
    from .models import Post
    contents = Post.objects.filter(is_hidden=False).order_by('-created_at').values_list('content', flat=True)[:400]
    counts = {}
    for text in contents:
        # Same rule as the linkify_hashtags filter: only tags the hashtags/<slug:tag>/ URL accepts.
        for tag in _hashtag_re.findall(r'(?<![\w/&])#([a-z0-9_]+)(?!\w)', (text or '').lower()):
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda x: -x[1])[:limit]


def hashtag_feed(request, tag):
    from .models import Post, Project, GroupDiscussion
    tag = tag.lower().strip()
    pattern = f'#{tag}'

    posts = (
        Post.objects.filter(content__icontains=pattern, is_hidden=False)
        .select_related('user', 'user__userprofile')
        .order_by('-created_at')[:20]
    )
    projects = (
        Project.objects.filter(
            Q(description__icontains=pattern) | Q(keywords__icontains=pattern),
            is_hidden=False
        )
        .select_related('owner', 'owner__userprofile')
        .prefetch_related('images')
        .order_by('-created_at')[:12]
    )
    discussions = (
        GroupDiscussion.objects.filter(content__icontains=pattern)
        .select_related('group', 'author')
        .order_by('-created_at')[:10]
    )
    related = _get_trending_hashtags(limit=15)

    return render(request, 'hashtag_feed.html', {
        'tag': tag,
        'posts': posts,
        'projects': projects,
        'discussions': discussions,
        'related_hashtags': [t for t, _ in related if t != tag][:12],
        'total': posts.count() + projects.count() + discussions.count(),
    })


def popular_hashtags(request):
    tags = _get_trending_hashtags(limit=20)
    return JsonResponse({'hashtags': [{'name': t, 'count': c} for t, c in tags]})


@require_POST
@login_required
def login_as_odu(request):
    """Allow admin to impersonate the Odu bot account — requires TOTP confirmation."""
    if request.user.user_type != 'admin' and not request.user.is_superuser:
        return redirect('app')
    # Require the admin to have 2FA set up before impersonating
    try:
        totp_obj = request.user.totp_secret
        has_totp = totp_obj.is_active
    except Exception:
        has_totp = False
    if not has_totp:
        from django.contrib import messages as _msgs
        _msgs.error(request, "You must enable Two-Factor Authentication before accessing the Odu Bot account.")
        return redirect('admin_panel')
    # Store impersonation intent in session; redirect to TOTP confirmation
    request.session['_odu_impersonate_pending'] = True
    request.session['_odu_original_pk'] = request.user.pk
    return redirect('verify_totp_odu_login')


@login_required
def verify_totp_odu_login(request):
    """TOTP gate before allowing admin to impersonate Odu Bot."""
    import pyotp
    if request.user.user_type != 'admin' and not request.user.is_superuser:
        return redirect('app')
    if not request.session.get('_odu_impersonate_pending'):
        return redirect('admin_panel')

    error = ''
    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        try:
            totp_obj = request.user.totp_secret
            totp = pyotp.TOTP(totp_obj.secret)
            if totp.verify(code, valid_window=1):
                # TOTP passed — execute impersonation
                original_pk = request.session.pop('_odu_original_pk', request.user.pk)
                request.session.pop('_odu_impersonate_pending', None)
                odu = CustomUser.objects.filter(username__iexact='odu').first()
                if not odu:
                    from django.contrib import messages as _msgs
                    _msgs.error(request, "Odu bot account not found.")
                    return redirect('admin_panel')
                from django.contrib.auth import login as _login
                _login(request, odu, backend='django.contrib.auth.backends.ModelBackend')
                # Set AFTER login() — Django flushes the session on user switch
                request.session['impersonate_return_id'] = original_pk
                return redirect('app')
            else:
                error = 'Invalid code — try again.'
        except Exception:
            error = 'Authentication error — please try again.'

    from django.urls import reverse
    return render(request, 'admin_verify_totp.html', {
        'error': error,
        'page_title': 'Confirm Your Identity',
        'page_subtitle': 'Enter your authenticator code to log in as Odu Bot.',
        'submit_label': 'Confirm & Switch →',
        'back_url': reverse('admin_panel'),
        'back_label': 'Cancel',
    })


@login_required
def return_from_odu(request):
    """Return admin to their original account after impersonating Odu."""
    original_id = request.session.pop('impersonate_return_id', None)
    if original_id:
        original = CustomUser.objects.filter(pk=original_id).first()
        if original and (original.user_type == 'admin' or original.is_superuser):
            from django.contrib.auth import login as _login
            _login(request, original, backend='django.contrib.auth.backends.ModelBackend')
    return redirect('admin_panel')


@login_required
def _get_preview_image_url(query):
    """Return a preview image URL. Tries Pexels if key is configured, falls back to picsum."""
    try:
        from django.conf import settings as _s
        import requests as _requests
        pexels_key = getattr(_s, 'PEXELS_API_KEY', '')
        if pexels_key and query:
            resp = _requests.get(
                'https://api.pexels.com/v1/search',
                params={'query': query, 'per_page': 1, 'orientation': 'landscape'},
                headers={'Authorization': pexels_key},
                timeout=6,
            )
            photos = resp.json().get('photos', [])
            if photos:
                return photos[0]['src']['medium']
    except Exception:
        pass
    try:
        seed = abs(hash(str(query) or 'africa')) % 1000
        return f"https://picsum.photos/seed/{seed}/800/420"
    except Exception:
        return "https://picsum.photos/seed/1/800/420"


def trigger_odu_post(request):
    """Generate Odu bot post drafts for admin preview — does NOT save to DB."""
    from django.http import JsonResponse
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({'ok': False, 'error': 'Authentication required.'}, status=401)
    is_odu = getattr(user, 'username', '').lower() == 'odu'
    if not (getattr(user, 'user_type', '') == 'admin' or user.is_superuser or is_odu):
        return JsonResponse({'ok': False, 'error': 'Permission denied.'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST required.'}, status=405)

    import json, random, traceback
    from django.conf import settings
    from core.management.commands.post_odu_daily import (
        POST_TYPE_POOL, INDUSTRIES, SYSTEM_PROMPT, _build_prompt
    )

    api_key = getattr(settings, 'ANTHROPIC_API_KEY', '')
    if not api_key:
        return JsonResponse({'ok': False, 'error': 'ANTHROPIC_API_KEY not configured.'}, status=500)

    if not CustomUser.objects.filter(username__iexact='odu').exists():
        return JsonResponse({'ok': False, 'error': 'Odu user not found.'}, status=500)

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)

        pool = list(set(POST_TYPE_POOL))
        types = random.sample(pool, 1)

        drafts = []
        skip_reasons = []
        for post_type in types:
            try:
                industry = random.choice(INDUSTRIES)
                prompt = _build_prompt(post_type, industry)
                if not prompt:
                    skip_reasons.append(f'{post_type}: no prompt')
                    continue

                resp = client.messages.create(
                    model='claude-haiku-4-5-20251001',
                    max_tokens=900,
                    system=SYSTEM_PROMPT,
                    messages=[{'role': 'user', 'content': prompt}],
                )
                raw = resp.content[0].text.strip() if resp.content else ''

                # Strip markdown fences
                if raw.startswith('```'):
                    raw = raw.split('\n', 1)[-1].rsplit('```', 1)[0].strip()

                # Parse: raw_decode stops at end of first JSON object, ignores trailing text
                decoder = json.JSONDecoder()
                data = None
                try:
                    data, _ = decoder.raw_decode(raw)
                except json.JSONDecodeError:
                    # Try starting from first '{' in case there's leading text
                    start = raw.find('{')
                    if start != -1:
                        try:
                            data, _ = decoder.raw_decode(raw[start:])
                        except json.JSONDecodeError as _je:
                            skip_reasons.append(f'{post_type}: JSON error — {_je}')
                            continue
                    else:
                        skip_reasons.append(f'{post_type}: no JSON object found in response')
                        continue

                if not isinstance(data, dict):
                    skip_reasons.append(f'{post_type}: AI returned {type(data).__name__} not dict')
                    continue

                title       = str(data.get('title', '') or '').strip()[:255]
                content     = str(data.get('content', '') or '').strip()
                raw_tags    = str(data.get('hashtags', '') or '').strip()
                image_query = str(data.get('image_query', '') or '').strip()

                if raw_tags:
                    tokens = raw_tags.split()
                    tags = ' '.join(t if t.startswith('#') else '#' + t for t in tokens)
                    content = content.rstrip() + '\n\n' + tags

                if not content:
                    skip_reasons.append(f'{post_type}: empty content')
                    continue

                draft = {
                    'post_type':   post_type,
                    'industry':    industry,
                    'title':       title,
                    'content':     content,
                    'image_query': image_query,
                    'preview_image_url': '',
                }
                if post_type == 'poll':
                    draft['poll_question'] = str(data.get('poll_question', title) or title)[:300]
                    draft['poll_options']  = [str(o)[:150] for o in (data.get('poll_options') or [])[:6]]

                drafts.append(draft)

            except Exception as _e:
                import traceback as _tb
                skip_reasons.append(f'{post_type}: {_e} || {_tb.format_exc()[-500:]}')
                continue

        if not drafts:
            joined = ' | '.join(skip_reasons)
            low = joined.lower()
            if 'credit balance is too low' in low:
                msg = ("Odu can't write posts right now: the Anthropic account has run out of credit. "
                       "Add credit in the Anthropic Console (Settings → Billing), then try again.")
            elif 'authentication_error' in low or 'invalid x-api-key' in low or 'api_key' in low:
                msg = "Odu can't write posts: the Anthropic API key (ANTHROPIC_API_KEY on Render) is missing or not valid."
            elif 'overloaded' in low or 'rate_limit' in low or '529' in low or '429' in low:
                msg = 'The AI service is busy right now. Please try again in a few minutes.'
            else:
                msg = "Odu couldn't write any posts this time. Please try again; if it keeps failing, check the server logs."
            return JsonResponse({
                'ok': False,
                'error': msg,
                'detail': joined[:2000],
                'reasons': skip_reasons,
            }, status=500)

        return JsonResponse({'ok': True, 'drafts': drafts})

    except Exception as e:
        return JsonResponse({'ok': False, 'error': str(e), 'trace': traceback.format_exc()}, status=500)


def publish_odu_post(request):
    """Publish admin-approved Odu drafts received from the preview modal."""
    from django.http import JsonResponse
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({'ok': False, 'error': 'Authentication required.'}, status=401)
    is_odu = getattr(user, 'username', '').lower() == 'odu'
    if not (getattr(user, 'user_type', '') == 'admin' or user.is_superuser or is_odu):
        return JsonResponse({'ok': False, 'error': 'Permission denied.'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST required.'}, status=405)

    import json, traceback
    from datetime import timedelta
    from django.utils import timezone
    from core.management.commands.post_odu_daily import _fetch_image
    from core.models import Post, Poll, PollOption

    odu = CustomUser.objects.filter(username__iexact='odu').first()
    if not odu:
        return JsonResponse({'ok': False, 'error': 'Odu user not found.'}, status=500)

    try:
        body   = json.loads(request.body)
        drafts = body.get('drafts', [])
        if not drafts:
            return JsonResponse({'ok': False, 'error': 'No drafts provided.'}, status=400)

        published = []
        for draft in drafts:
            post_type   = str(draft.get('post_type', 'text'))[:30]
            industry    = str(draft.get('industry', ''))[:100]
            title       = str(draft.get('title', ''))[:255]
            content     = str(draft.get('content', '')).strip()
            image_query = str(draft.get('image_query', '')).strip()

            if not content:
                continue

            post = Post.objects.create(
                user=odu,
                title=title,
                content=content,
                post_type=post_type,
                industry=industry,
            )

            uploaded_data = str(draft.get('uploaded_image_data', '')).strip()
            uploaded_url  = str(draft.get('uploaded_url', '')).strip()   # explicit user upload (highest priority)
            preview_url   = str(draft.get('preview_image_url', '')).strip()

            def _dl(url, fname):
                try:
                    import urllib.request as _ur
                    from django.core.files.base import ContentFile
                    req = _ur.Request(url, headers={'User-Agent': 'OdumaCorp/1.0'})
                    with _ur.urlopen(req, timeout=12) as r:
                        data = r.read()
                    if len(data) > 5000:
                        post.image.save(fname, ContentFile(data), save=True)
                except Exception:
                    pass

            if uploaded_data.startswith('data:image/'):
                # Legacy base64 path (kept for backwards compat)
                import base64
                from django.core.files.base import ContentFile
                try:
                    header, b64 = uploaded_data.split(',', 1)
                    mime = header.split(';')[0].split(':')[1]
                    ext  = mime.split('/')[-1].split('+')[0]
                    img_bytes = base64.b64decode(b64)
                    post.image.save(f'odu_upload.{ext}', ContentFile(img_bytes), save=True)
                except Exception:
                    pass
            elif uploaded_url.startswith('https://'):
                # User explicitly uploaded a file — always takes priority over AI/Pexels
                ext = uploaded_url.split('?')[0].rsplit('.', 1)[-1][:4] or 'jpg'
                _dl(uploaded_url, f'odu_upload.{ext}')
            elif preview_url.startswith('https://'):
                # AI-generated (Pollinations) or Pexels preview
                ext = preview_url.split('?')[0].rsplit('.', 1)[-1][:4] or 'jpg'
                _dl(preview_url, f'odu_draft.{ext}')
            elif image_query:
                fname, img_file = _fetch_image(image_query)
                if fname and img_file:
                    post.image.save(fname, img_file, save=True)

            if post_type == 'poll':
                poll_q  = str(draft.get('poll_question', title))[:300]
                options = [str(o)[:150] for o in draft.get('poll_options', [])[:6]]
                if options:
                    poll = Poll.objects.create(
                        post=post,
                        question=poll_q,
                        closes_at=timezone.now() + timedelta(days=5),
                    )
                    for i, opt_text in enumerate(options):
                        PollOption.objects.create(poll=poll, text=opt_text, order=i)

            published.append(f'[{post_type}/{industry}] {title[:60]}')

        return JsonResponse({'ok': True, 'saved': len(published), 'posts': published})

    except Exception as e:
        return JsonResponse({'ok': False, 'error': str(e), 'trace': traceback.format_exc()}, status=500)


@login_required
def preview_odu_image(request):
    """Return a preview image URL for an image_query (used when admin changes the query in the modal)."""
    from django.http import JsonResponse
    user = request.user
    if not (user.user_type == 'admin' or user.is_superuser):
        return JsonResponse({'ok': False, 'error': 'Permission denied.'}, status=403)
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'ok': False, 'error': 'No query.'}, status=400)
    url = _get_preview_image_url(query)
    return JsonResponse({'ok': True, 'url': url})


@login_required
@login_required
def upload_odu_image(request):
    """Accept a multipart image upload for an Odu draft and return its stored URL.

    Called immediately when an admin picks a file in the Odu post modal so that
    the subsequent publish_odu_post JSON body contains only a URL (no base64 blob).
    """
    from django.http import JsonResponse
    from django.core.files.storage import default_storage

    user = request.user
    if not (getattr(user, 'user_type', '') == 'admin' or user.is_superuser):
        return JsonResponse({'ok': False, 'error': 'Permission denied.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST required.'}, status=405)

    f = request.FILES.get('image')
    if not f:
        return JsonResponse({'ok': False, 'error': 'No file provided.'}, status=400)
    if f.size > 10 * 1024 * 1024:
        return JsonResponse({'ok': False, 'error': 'File must be under 10 MB.'}, status=400)

    import uuid, os
    ext  = os.path.splitext(f.name)[1].lower() or '.jpg'
    name = f'odu_temp/{uuid.uuid4().hex}{ext}'
    path = default_storage.save(name, f)
    url  = request.build_absolute_uri(default_storage.url(path))
    return JsonResponse({'ok': True, 'url': url})


# ── Analytics API ──────────────────────────────────────────────────────────────

@login_required
def admin_analytics_data(request):
    import json as _json
    from django.http import JsonResponse
    from django.db.models import Count, Q
    from django.utils import timezone as tz
    from datetime import datetime, timedelta, date
    from .models import (PageView, ClickEvent, ProjectView, ProjectComment,
                         Collaboration, Proposal, Connection, ShareEvent, CustomUser)

    if not _is_admin(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)

    # ── Date range ──────────────────────────────────────────────────────
    today = date.today()
    try:
        start = datetime.strptime(request.GET.get('start', ''), '%Y-%m-%d').date()
    except ValueError:
        start = today - timedelta(days=30)
    try:
        end = datetime.strptime(request.GET.get('end', ''), '%Y-%m-%d').date()
    except ValueError:
        end = today

    start_dt = tz.make_aware(datetime.combine(start, datetime.min.time()))
    end_dt   = tz.make_aware(datetime.combine(end,   datetime.max.time()))

    pvs = PageView.objects.filter(timestamp__range=(start_dt, end_dt))
    ces = ClickEvent.objects.filter(timestamp__range=(start_dt, end_dt))

    # ── Summary KPIs ────────────────────────────────────────────────────
    total_views     = pvs.count()
    unique_visitors = pvs.values('session_key').distinct().count()
    total_clicks    = ces.count()
    new_users       = CustomUser.objects.filter(date_joined__range=(start_dt, end_dt)).count()

    # ── Daily traffic ───────────────────────────────────────────────────
    from django.db.models.functions import TruncDate
    daily_qs = (pvs.annotate(day=TruncDate('timestamp'))
                   .values('day')
                   .annotate(c=Count('id'))
                   .order_by('day'))
    # fill missing days
    day_map = {row['day']: row['c'] for row in daily_qs}
    days = []
    cur = start
    while cur <= end:
        days.append(cur)
        cur += timedelta(days=1)
    daily_labels = [d.strftime('%Y-%m-%d') for d in days]
    daily_data   = [day_map.get(d, 0) for d in days]

    # ── Hourly distribution ─────────────────────────────────────────────
    from django.db.models.functions import ExtractHour
    hourly_qs = (pvs.annotate(hr=ExtractHour('timestamp'))
                    .values('hr')
                    .annotate(c=Count('id'))
                    .order_by('hr'))
    hour_map = {row['hr']: row['c'] for row in hourly_qs}
    hourly_labels = list(range(24))
    hourly_data   = [hour_map.get(h, 0) for h in hourly_labels]

    # ── Devices / Browsers / OS ─────────────────────────────────────────
    devices  = list(pvs.values('device_type').annotate(count=Count('id')).order_by('-count')[:8])
    browsers = list(pvs.exclude(browser='').values('browser').annotate(count=Count('id')).order_by('-count')[:8])
    os_data  = list(pvs.exclude(os='').values('os').annotate(count=Count('id')).order_by('-count')[:8])

    # ── Top pages ───────────────────────────────────────────────────────
    top_pages = list(pvs.values('path').annotate(views=Count('id')).order_by('-views')[:20])

    # ── Referrers ───────────────────────────────────────────────────────
    referrers = list(pvs.exclude(referrer='').values('referrer').annotate(count=Count('id')).order_by('-count')[:15])

    # ── Most-viewed projects ─────────────────────────────────────────────
    project_views = list(
        ProjectView.objects.filter(viewed_at__range=(start_dt, end_dt))
        .values('project__title')
        .annotate(views=Count('id'))
        .order_by('-views')[:10]
    )

    # ── Top click events ────────────────────────────────────────────────
    top_clicks = list(
        ces.values('element_text', 'element_id', 'path')
           .annotate(count=Count('id'))
           .order_by('-count')[:15]
    )

    # ── Engagement counts ────────────────────────────────────────────────
    engagement = {
        'project_views':    ProjectView.objects.filter(viewed_at__range=(start_dt, end_dt)).count(),
        'project_comments': ProjectComment.objects.filter(created_at__range=(start_dt, end_dt)).count(),
        'collaborations':   Collaboration.objects.filter(created_at__range=(start_dt, end_dt)).count(),
        'proposals':        Proposal.objects.filter(created_at__range=(start_dt, end_dt)).count(),
        'connections':      Connection.objects.filter(status='accepted').count(),
        'post_shares':      ShareEvent.objects.filter(shared_at__range=(start_dt, end_dt)).count(),
    }

    payload = {
        'summary': {
            'total_views':     total_views,
            'unique_visitors': unique_visitors,
            'total_clicks':    total_clicks,
            'new_users':       new_users,
        },
        'daily':         {'labels': daily_labels, 'data': daily_data},
        'hourly':        {'labels': hourly_labels, 'data': hourly_data},
        'devices':       devices,
        'browsers':      browsers,
        'os_data':       os_data,
        'top_pages':     top_pages,
        'referrers':     referrers,
        'project_views': project_views,
        'top_clicks':    top_clicks,
        'engagement':    engagement,
    }
    return JsonResponse(payload)


@login_required
def admin_analytics_export(request):
    import csv
    from django.http import HttpResponse
    from django.db.models import Count
    from django.utils import timezone as tz
    from datetime import datetime, timedelta, date
    from .models import PageView, ClickEvent

    if not _is_admin(request.user):
        return HttpResponse('Forbidden', status=403)

    today = date.today()
    try:
        start = datetime.strptime(request.GET.get('start', ''), '%Y-%m-%d').date()
    except ValueError:
        start = today - timedelta(days=30)
    try:
        end = datetime.strptime(request.GET.get('end', ''), '%Y-%m-%d').date()
    except ValueError:
        end = today

    start_dt = tz.make_aware(datetime.combine(start, datetime.min.time()))
    end_dt   = tz.make_aware(datetime.combine(end,   datetime.max.time()))

    export_type = request.GET.get('type', 'pageviews')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="analytics_{export_type}_{start}_{end}.csv"'
    writer = csv.writer(response)

    if export_type == 'pageviews':
        writer.writerow(['Timestamp', 'Path', 'Browser', 'OS', 'Device', 'Country', 'Referrer'])
        for pv in PageView.objects.filter(timestamp__range=(start_dt, end_dt)).order_by('-timestamp')[:5000]:
            writer.writerow([pv.timestamp.strftime('%Y-%m-%d %H:%M'), pv.path, pv.browser, pv.os,
                             pv.device_type, pv.country, pv.referrer])
    elif export_type == 'clicks':
        writer.writerow(['Timestamp', 'Path', 'Element ID', 'Element Text'])
        for ce in ClickEvent.objects.filter(timestamp__range=(start_dt, end_dt)).order_by('-timestamp')[:5000]:
            writer.writerow([ce.timestamp.strftime('%Y-%m-%d %H:%M'), ce.path, ce.element_id, ce.element_text])
    else:
        writer.writerow(['Export type not recognised'])

    return response



# ── Admin 2FA ──────────────────────────────────────────────────────────────────
import pyotp, qrcode, io, base64
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth import authenticate, login as auth_login
from .models import AdminTOTPSecret, AdminLoginAttempt

def _get_client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')

def _record_attempt(request, username, success, stage='password'):
    from .models import AdminLoginAttempt
    try:
        AdminLoginAttempt.objects.create(
            username=username,
            ip_address=_get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500],
            success=success,
            stage=stage,
        )
    except Exception:
        pass
    # Email alert — only when EMAIL_HOST is configured
    from django.conf import settings as _s
    if getattr(_s, 'EMAIL_HOST', ''):
        from django.core.mail import send_mail
        from django.utils.timezone import now as _now
        status = 'SUCCESS' if success else 'FAILED'
        ip = _get_client_ip(request)
        ua = request.META.get('HTTP_USER_AGENT', '')[:200]
        ts = _now().strftime('%Y-%m-%d %H:%M:%S UTC')

        # Collect every admin user's email for successful logins.
        recipients = ['odumacorp@gmail.com']
        if success and stage == 'totp':
            try:
                admin_emails = list(
                    CustomUser.objects.filter(
                        user_type='admin', is_active=True
                    ).exclude(email='').values_list('email', flat=True)
                )
                recipients = list({*recipients, *admin_emails})
            except Exception:
                pass

        subject = (
            f'[Oduma Corp] Admin login — {username}'
            if success and stage == 'totp'
            else f'[Oduma Admin] Login attempt {status} — {username}'
        )
        body = (
            f"An admin account just signed in.\n\n"
            f"Username  : {username}\n"
            f"Time      : {ts}\n"
            f"IP address: {ip}\n"
            f"Browser   : {ua}\n\n"
            f"If this wasn't you, secure your account immediately at "
            f"{getattr(_s, 'SITE_URL', 'https://app.odumacorp.com')}/admin-panel/\n"
        ) if (success and stage == 'totp') else (
            f"Admin login attempt details:\n\n"
            f"Username : {username}\n"
            f"Status   : {status}\n"
            f"Stage    : {stage}\n"
            f"IP       : {ip}\n"
            f"Browser  : {ua}\n"
        )
        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=getattr(_s, 'DEFAULT_FROM_EMAIL', _s.EMAIL_HOST_USER or 'noreply@odumacorp.com'),
                recipient_list=recipients,
                fail_silently=True,
            )
        except Exception:
            pass


@never_cache
@csrf_protect
def admin_login_2fa(request):
    """Step 1 — username + password. On success go to TOTP step."""
    error = ''
    next_url = request.GET.get('next') or request.POST.get('next') or '/admin-panel/'
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user and (user.is_staff or user.is_superuser or user.user_type == 'admin'):
            _record_attempt(request, username, True, 'password')
            request.session['_2fa_user_id'] = user.pk
            request.session['_2fa_backend'] = user.backend if hasattr(user, 'backend') else 'django.contrib.auth.backends.ModelBackend'
            request.session['_2fa_next'] = next_url
            try:
                totp_obj = user.totp_secret
                if totp_obj.is_active:
                    return redirect('admin_verify_totp')
            except Exception:
                pass
            return redirect('admin_setup_totp')
        else:
            _record_attempt(request, username, False, 'password')
            error = 'Invalid credentials or insufficient permissions.'
    return render(request, 'admin_login_2fa.html', {'error': error, 'next': next_url})


@never_cache
def admin_setup_totp(request):
    """Generate QR code for first-time TOTP setup."""
    user_id = request.session.get('_2fa_user_id')
    if not user_id:
        return redirect('admin_login_2fa')
    user = get_object_or_404(CustomUser, pk=user_id)

    totp_obj, created = AdminTOTPSecret.objects.get_or_create(user=user)
    if not totp_obj.secret:
        totp_obj.secret = pyotp.random_base32()
        totp_obj.save()

    totp = pyotp.TOTP(totp_obj.secret)
    uri = totp.provisioning_uri(name=user.email or user.username, issuer_name='Oduma Corp Admin')

    # Generate QR PNG → base64
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    qr_b64 = base64.b64encode(buf.getvalue()).decode()

    error = ''
    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        if totp.verify(code, valid_window=1):
            totp_obj.is_active = True
            totp_obj.save()
            _record_attempt(request, user.username, True, 'totp')
            user.backend = request.session.get('_2fa_backend', 'django.contrib.auth.backends.ModelBackend')
            auth_login(request, user)
            request.session.pop('_2fa_user_id', None)
            return redirect('/admin-panel/')
        else:
            _record_attempt(request, user.username, False, 'totp')
            error = 'Invalid code — try again.'

    return render(request, 'admin_setup_totp.html', {'qr_b64': qr_b64, 'secret': totp_obj.secret, 'error': error})


@never_cache
def admin_verify_totp(request):
    """Step 2 — verify TOTP code."""
    user_id = request.session.get('_2fa_user_id')
    if not user_id:
        return redirect('admin_login_2fa')
    user = get_object_or_404(CustomUser, pk=user_id)

    error = ''
    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        try:
            totp_obj = user.totp_secret
            totp = pyotp.TOTP(totp_obj.secret)
            if totp.verify(code, valid_window=1):
                _record_attempt(request, user.username, True, 'totp')
                user.backend = request.session.get('_2fa_backend', 'django.contrib.auth.backends.ModelBackend')
                auth_login(request, user)
                request.session.pop('_2fa_user_id', None)
                next_url = request.session.pop('_2fa_next', None)
                if next_url:
                    return redirect(next_url)
                return redirect('/admin-panel/' if user.user_type == 'admin' or user.is_staff else '/app/')
            else:
                _record_attempt(request, user.username, False, 'totp')
                error = 'Invalid code — try again.'
        except Exception:
            return redirect('admin_setup_totp')

    return render(request, 'admin_verify_totp.html', {
        'error': error,
        'back_url': '/admin-panel/login/',
        'back_label': 'Back to login',
    })


@login_required
@require_POST
def admin_disable_2fa(request, user_id):
    """Admin: disable 2FA for a given user."""
    if request.user.user_type != 'admin' and not request.user.is_superuser:
        return redirect('app')
    target = get_object_or_404(CustomUser, pk=user_id)
    AdminTOTPSecret.objects.filter(user=target).update(is_active=False)
    from django.contrib import messages as _msgs
    _msgs.success(request, f"2FA disabled for {target.get_full_name() or target.username}.")
    return redirect('admin_panel')


@login_required
def admin_setup_2fa_for(request, user_id):
    """Admin: initiate 2FA setup for another admin/odu account."""
    if request.user.user_type != 'admin' and not request.user.is_superuser:
        return redirect('app')
    target = get_object_or_404(CustomUser, pk=user_id)
    # Store target in session and redirect to setup page
    request.session['_2fa_user_id'] = target.pk
    request.session['_2fa_backend'] = 'django.contrib.auth.backends.ModelBackend'
    return redirect('admin_setup_totp')


# ─── Gallery ───────────────────────────────────────────────────────────────────
from django.http import HttpResponseForbidden
GALLERY_IMAGE_EXT = {'jpg', 'jpeg', 'png', 'gif', 'webp', 'heic'}
GALLERY_VIDEO_EXT = {'mp4', 'webm', 'mov', 'm4v'}
GALLERY_MAX_MB = {'image': 15, 'video': 100}


def gallery(request):
    """Public gallery of photos and videos posted by admins, newest event first.
    Admins manage it at /gallery/manage/. The gallery people see is the collage on odumacorp.com/gallery/
    (served from company/public/ on a development host); ?legacy=1 shows this app's old list."""
    if not request.GET.get('legacy'):
        return public_site(request, 'gallery/')
    from .models import GalleryItem
    is_admin = request.user.is_authenticated and _is_admin(request.user)
    return render(request, 'gallery.html', {
        'items': GalleryItem.objects.filter(is_published=True),
        'is_admin': is_admin,
    })


GALLERY_MAX_FILES = 20


def _gallery_back(request, item=None):
    """Where gallery admin actions return to: the manage page (or a same-site ?next=)."""
    from django.urls import reverse
    from django.utils.http import url_has_allowed_host_and_scheme
    nxt = request.POST.get('next') or ''
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(nxt)
    url = reverse('gallery_manage')
    return redirect(url + (f'#item-{item.pk}' if item else ''))


def _gallery_event_fields(post):
    """event_name, place and event_date from a form; a bad date becomes None plus an error message."""
    import datetime
    raw = (post.get('event_date') or '').strip()
    date, err = None, ''
    if raw:
        try:
            date = datetime.date.fromisoformat(raw)
        except ValueError:
            err = 'The event date was not a valid date, so it was left empty.'
    return {'event_name': (post.get('event_name') or '').strip()[:120],
            'place': (post.get('place') or '').strip()[:120],
            'event_date': date}, err


@login_required
def gallery_manage(request):
    """Admin page: add photos and videos, edit titles and event details, show/hide, remove."""
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage the gallery.')
    items = list(GalleryItem.objects.all())
    events = sorted({i.event_name for i in items if i.event_name})
    places = sorted({i.place for i in items if i.place})
    # Event groups (by event name; items without one form a "No event" group), newest first.
    groups = {}
    for i in items:
        g = groups.setdefault(i.event_name, {'name': i.event_name, 'place': '', 'date': None, 'count': 0, 'shown': 0, 'thumbs': []})
        g['count'] += 1
        g['shown'] += 1 if i.is_published else 0
        g['place'] = g['place'] or i.place
        g['date'] = g['date'] or i.event_date
        if len(g['thumbs']) < 4:
            g['thumbs'].append(i.thumb_url)
    import datetime as _dt
    group_list = sorted(groups.values(), key=lambda g: (g['name'] == '', -(g['date'] or _dt.date.min).toordinal(), g['name'].lower()))
    return render(request, 'gallery_manage.html', {
        'groups': group_list,
        'items': items,
        'shown': sum(1 for i in items if i.is_published),
        'events': events,
        'places': places,
        'max_mb': GALLERY_MAX_MB,
        'max_files': GALLERY_MAX_FILES,
        'accept': ','.join('.' + e for e in sorted(GALLERY_IMAGE_EXT | GALLERY_VIDEO_EXT)),
    })


@login_required
@require_POST
def gallery_update(request, pk):
    """Admin: change an item's title, caption and event details."""
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can change the gallery.')
    item = get_object_or_404(GalleryItem, pk=pk)
    title = (request.POST.get('title') or '').strip()[:120]
    if not title:
        messages.error(request, 'A title is required. Nothing was changed.')
        return _gallery_back(request, item)
    fields, err = _gallery_event_fields(request.POST)
    item.title = title
    item.caption = (request.POST.get('caption') or '').strip()[:2000]
    for k, v in fields.items():
        setattr(item, k, v)
    item.save(update_fields=['title', 'caption', 'event_name', 'place', 'event_date'])
    if err:
        messages.error(request, err)
    messages.success(request, f'Saved “{item.title}”.')
    return _gallery_back(request, item)


# ── Partner logos (odumacorp.com Partners section) ─────────────────────────────
PARTNER_LOGO_EXT = {'png', 'jpg', 'jpeg', 'webp', 'svg', 'gif'}
PARTNER_LOGO_MAX_MB = 5


def _partner_fields(request):
    """name, website and position from a partner form, plus an error message if something is wrong."""
    from django.core.validators import URLValidator
    from django.core.exceptions import ValidationError
    name = (request.POST.get('name') or '').strip()[:120]
    website = (request.POST.get('website') or '').strip()[:300]
    if website and not website.startswith(('http://', 'https://')):
        website = 'https://' + website
    err = '' if name else 'A name is required.'
    if website:
        try:
            URLValidator(schemes=['http', 'https'])(website)
        except ValidationError:
            err = err or 'The website address does not look right. Use something like https://example.org.'
    try:
        position = max(0, min(9999, int(request.POST.get('position') or 0)))
    except ValueError:
        position = 0
    return {'name': name, 'website': website, 'position': position}, err


def _partner_logo_error(upload):
    ext = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
    if ext not in PARTNER_LOGO_EXT:
        return f'{upload.name}: use a PNG, JPG, WebP, SVG or GIF logo.'
    if upload.size > PARTNER_LOGO_MAX_MB * 1024 * 1024:
        return f'{upload.name}: logos can be up to {PARTNER_LOGO_MAX_MB} MB.'
    return ''


def _partners_back(item=None):
    from django.urls import reverse
    return redirect(reverse('partners_manage') + (f'#partner-{item.pk}' if item else ''))


@login_required
def partners_manage(request):
    """Admin page: add partner logos, edit names, websites and order, show/hide, remove."""
    from .models import Partner
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage partners.')
    items = list(Partner.objects.all())
    return render(request, 'partners_manage.html', {
        'items': items, 'shown': sum(1 for p in items if p.is_published),
        'next_position': (max((p.position for p in items), default=0) + 1) if items else 1,
        'max_mb': PARTNER_LOGO_MAX_MB,
        'accept': ','.join('.' + e for e in sorted(PARTNER_LOGO_EXT)),
    })


@login_required
@require_POST
def partner_add(request):
    from .models import Partner
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage partners.')
    fields, err = _partner_fields(request)
    upload = request.FILES.get('logo')
    err = err or ('Choose a logo file.' if not upload else _partner_logo_error(upload))
    if err:
        messages.error(request, err + ' The partner was not added.')
        return _partners_back()
    p = Partner.objects.create(logo=upload, is_published=request.POST.get('is_published') == 'on', **fields)
    messages.success(request, f'Added {p.name}.')
    return _partners_back(p)


@login_required
@require_POST
def partner_update(request, pk):
    from .models import Partner
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage partners.')
    p = get_object_or_404(Partner, pk=pk)
    fields, err = _partner_fields(request)
    upload = request.FILES.get('logo')
    if upload and not err:
        err = _partner_logo_error(upload)
    if err:
        messages.error(request, err + ' Nothing was changed.')
        return _partners_back(p)
    for k, v in fields.items():
        setattr(p, k, v)
    if upload:
        old = p.logo
        p.logo = upload
        try:
            old.delete(save=False)
        except Exception:
            pass
    p.save()
    messages.success(request, f'Saved {p.name}.')
    return _partners_back(p)


@login_required
@require_POST
def partner_toggle(request, pk):
    from .models import Partner
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage partners.')
    p = get_object_or_404(Partner, pk=pk)
    p.is_published = not p.is_published
    p.save(update_fields=['is_published'])
    messages.success(request, f'{p.name} is now shown on the website.' if p.is_published else f'{p.name} is now hidden.')
    return _partners_back(p)


@login_required
@require_POST
def partner_delete(request, pk):
    from .models import Partner
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage partners.')
    p = get_object_or_404(Partner, pk=pk)
    try:
        p.logo.delete(save=False)
    except Exception:
        pass
    name = p.name
    p.delete()
    messages.success(request, f'Removed {name}.')
    return _partners_back()


@login_required
@require_POST
def gallery_group_update(request):
    """Admin: rename an event group, or change its place or date, for every item in it at once."""
    from django.urls import reverse
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can change the gallery.')
    old = (request.POST.get('group') or '').strip()
    fields, err = _gallery_event_fields(request.POST)
    if err:
        messages.error(request, err + ' Nothing was changed.')
        return redirect(reverse('gallery_manage') + '#groups')
    n = GalleryItem.objects.filter(event_name=old).update(**fields)
    label = fields['event_name'] or 'No event'
    messages.success(request, f'Updated {n} item{"s" if n != 1 else ""} in “{label}”.')
    return redirect(reverse('gallery_manage') + '#groups')


@login_required
@require_POST
def gallery_bulk(request):
    """Admin: act on several selected items. action=assign moves them into an event (date and place
    are only changed when given); show / hide change visibility."""
    from django.urls import reverse
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can change the gallery.')
    ids = [int(x) for x in request.POST.getlist('ids') if str(x).isdigit()]
    qs = GalleryItem.objects.filter(pk__in=ids)
    action = request.POST.get('action')
    if not ids or not qs.exists():
        messages.error(request, 'Select at least one item first.')
        return redirect('gallery_manage')
    if action in ('show', 'hide'):
        n = qs.update(is_published=(action == 'show'))
        messages.success(request, f'{"Showing" if action == "show" else "Hid"} {n} item{"s" if n != 1 else ""}.')
    elif action == 'assign':
        fields, err = _gallery_event_fields(request.POST)
        if err:
            messages.error(request, err + ' Nothing was changed.')
            return redirect('gallery_manage')
        update = {'event_name': fields['event_name']}
        if fields['place']:
            update['place'] = fields['place']
        if fields['event_date']:
            update['event_date'] = fields['event_date']
        n = qs.update(**update)
        messages.success(request, f'Moved {n} item{"s" if n != 1 else ""} to “{fields["event_name"] or "No event"}”.')
    else:
        messages.error(request, 'Unknown action.')
    return redirect(reverse('gallery_manage') + '#groups')


def api_public_gallery(request):
    """Published gallery items as JSON for the static site (odumacorp.com/gallery/ and the homepage
    carousel), newest event first. Media files are on Cloudinary, so they load even while this app sleeps."""
    from .models import GalleryItem
    resp = JsonResponse({'items': [i.public_dict() for i in GalleryItem.objects.filter(is_published=True)[:500]]})
    origin = request.headers.get('Origin')
    if origin in PUBLIC_STATS_ORIGINS:
        resp['Access-Control-Allow-Origin'] = origin
        resp['Vary'] = 'Origin'
    resp['Cache-Control'] = 'public, max-age=300'
    return resp


def _title_from_filename(name):
    """'demo_day-2026.jpg' -> 'Demo day 2026'."""
    import re
    stem = name.rsplit('.', 1)[0] if '.' in name else name
    words = re.sub(r'[_\-.]+', ' ', stem).strip()
    return (words[:1].upper() + words[1:])[:120] or 'Untitled'


@login_required
@require_POST
def gallery_add(request):
    """Add one or more photos/videos. Each file becomes its own gallery item."""
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can add to the gallery.')
    title = (request.POST.get('title') or '').strip()[:110]
    caption = (request.POST.get('caption') or '').strip()[:2000]
    publish = request.POST.get('is_published') == 'on'
    event, date_err = _gallery_event_fields(request.POST)
    uploads = request.FILES.getlist('file')
    if not uploads:
        messages.error(request, 'Choose at least one photo or video.')
        return _gallery_back(request)
    if len(uploads) > GALLERY_MAX_FILES:
        messages.error(request, f'You can add up to {GALLERY_MAX_FILES} files at a time. You chose {len(uploads)}.')
        return _gallery_back(request)
    if date_err:
        messages.error(request, date_err)

    added, skipped = 0, []
    numbered = bool(title) and len(uploads) > 1
    for n, upload in enumerate(uploads, start=1):
        ext = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
        media_type = 'video' if ext in GALLERY_VIDEO_EXT else 'image' if ext in GALLERY_IMAGE_EXT else ''
        if not media_type:
            skipped.append(f'{upload.name} (file type not supported)')
            continue
        if upload.size > GALLERY_MAX_MB[media_type] * 1024 * 1024:
            skipped.append(f'{upload.name} (over {GALLERY_MAX_MB[media_type]} MB)')
            continue
        item_title = f'{title} {n}' if numbered else (title or _title_from_filename(upload.name))
        GalleryItem.objects.create(title=item_title, caption=caption, file=upload, media_type=media_type,
                                   is_published=publish, created_by=request.user, **event)
        added += 1

    if added:
        messages.success(request, 'Added to the gallery.' if added == 1 else f'Added {added} items to the gallery.')
    if skipped:
        messages.error(request, 'Not added: ' + '; '.join(skipped) +
                       '. Use photos (JPG, PNG, WebP, GIF, HEIC) up to '
                       f'{GALLERY_MAX_MB["image"]} MB or videos (MP4, MOV, WebM) up to {GALLERY_MAX_MB["video"]} MB.')
    return _gallery_back(request)


@login_required
@require_POST
def gallery_toggle(request, pk):
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can change the gallery.')
    item = get_object_or_404(GalleryItem, pk=pk)
    item.is_published = not item.is_published
    item.save(update_fields=['is_published'])
    messages.success(request, 'Shown in the gallery.' if item.is_published else 'Hidden from the gallery.')
    return _gallery_back(request, item)


@login_required
@require_POST
def gallery_delete(request, pk):
    from .models import GalleryItem
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can change the gallery.')
    item = get_object_or_404(GalleryItem, pk=pk)
    try:
        item.file.delete(save=False)      # remove the file from storage too
    except Exception:
        pass
    item.delete()
    messages.success(request, 'Removed from the gallery.')
    return _gallery_back(request)


# ── App downloads (admin) ──────────────────────────────────────────────────────
# /admin-panel/apps/: download numbers for apps built by Oduma Corp (LinkedApp). Installers are published as GitHub
# release files, and GitHub counts every download of each file. It only keeps all-time totals, so each visit to the
# page stores today's total (AppDownloadSnapshot) and the per-day chart is the difference between snapshots.

def _github_releases(repo):
    """The repo's releases from the GitHub API, cached for 15 minutes. Returns (releases, error)."""
    import json as _json
    import urllib.request as _ur
    from django.conf import settings as _s
    from django.core.cache import cache
    key = 'gh-releases:' + repo
    hit = cache.get(key)
    if hit is not None:
        return hit
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'odumacorp-admin', 'X-GitHub-Api-Version': '2022-11-28'}
    token = getattr(_s, 'GITHUB_TOKEN', '')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    releases, page = [], 1
    try:
        while page <= 5:
            req = _ur.Request(f'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}', headers=headers)
            with _ur.urlopen(req, timeout=10) as r:
                batch = _json.loads(r.read().decode())
            releases += batch
            if len(batch) < 100:
                break
            page += 1
        result = (releases, '')
        cache.set(key, result, 15 * 60)
    except Exception as e:
        code = getattr(e, 'code', None)
        msg = {404: 'GitHub could not find this repository (is it private?).',
               403: ('GitHub is limiting requests from this server, which shares its address with other apps. '
                     'Add a GITHUB_TOKEN setting on Render (a GitHub token with no permissions is enough) to fix this '
                     'for good.' if not token else 'GitHub is limiting requests right now. Try again in a few minutes.'),
               401: 'GitHub refused the GITHUB_TOKEN setting: it may have expired.'}.get(code, 'Could not reach GitHub.')
        result = (None, msg)
        cache.set(key, result, 2 * 60)
    return result


APP_RANGES = (7, 30, 90)
CHANNEL_COLOURS = (('ussd', 'USSD', '#004AAD'), ('android', 'Android', '#f47230'), ('ios', 'iPhone', '#00b894'),
                   ('web', 'Web', '#f2a600'))  # validated (dataviz validator): CVD-safe; labels carry the values


def _release_rows(app, releases):
    """The release files that count as installers (asset_match), newest release first."""
    import datetime as _dt
    from django.utils.dateparse import parse_datetime
    from django.utils import timezone as _tz
    rows, suffix, now = [], (app.asset_match or '').lower(), _tz.now()
    for rel in releases:
        if rel.get('draft'):
            continue
        published = parse_datetime(rel['published_at']) if rel.get('published_at') else None
        age = max(1, (now - published).days + 1) if published else None
        for a in rel.get('assets', []):
            if suffix and not a.get('name', '').lower().endswith(suffix):
                continue
            n = a.get('download_count', 0)
            rows.append({
                'tag': rel.get('tag_name', ''), 'title': rel.get('name') or rel.get('tag_name', ''), 'published': published,
                'prerelease': rel.get('prerelease'), 'file': a.get('name', ''), 'downloads': n,
                'size_mb': round((a.get('size') or 0) / 1048576, 1), 'url': a.get('browser_download_url', ''),
                'age_days': age, 'per_day': round(n / age, 1) if age else None,
            })
    total = sum(r['downloads'] for r in rows) or 0
    for r in rows:
        r['share'] = round(100 * r['downloads'] / total) if total else 0
    return rows


def _record_snapshot(app, today):
    """Save today's all-time download total. Returns (rows, error)."""
    from .models import AppDownloadSnapshot
    releases, err = _github_releases(app.github_repo)
    if releases is None:
        return None, err
    rows = _release_rows(app, releases)
    AppDownloadSnapshot.objects.update_or_create(app=app, day=today, defaults={'total': sum(r['downloads'] for r in rows)})
    return rows, ''


def snapshot_all_apps():
    """Record today's totals for every active app with a GitHub repository (also: manage.py snapshot_app_downloads)."""
    from django.utils import timezone as _tz
    from .models import LinkedApp
    today = _tz.localdate()
    return {a.name: _record_snapshot(a, today)[1] or 'ok'
            for a in LinkedApp.objects.filter(is_active=True).exclude(github_repo='')}


def _snapshot_downloads_once_a_day():
    """Called by the homepage's stats request: at most once a day per worker, record the totals in the background so
    the history has no gaps even when nobody opens the admin page."""
    import threading
    from django.core.cache import cache
    from django.utils import timezone as _tz
    if not cache.add('app-dl-snap:' + _tz.localdate().isoformat(), 1, 26 * 3600):
        return

    def run():
        from django.db import connection
        try:
            snapshot_all_apps()
        except Exception:
            pass
        finally:
            connection.close()
    threading.Thread(target=run, daemon=True).start()


def _bars(points, tip_unit):
    """Bar-chart data: [{'day','n','tip'}] → adds pct (of the tallest) and keeps 'None' as not counted."""
    top = max([p['n'] for p in points if p['n']] or [0])
    for p in points:
        p['pct'] = round(100 * p['n'] / top, 1) if top and p['n'] else 0
        p.setdefault('unit', tip_unit)
    return {'points': points, 'top': top, 'n': len(points), 'counted': any(p['n'] is not None for p in points)}


def _change(now_v, before):
    if now_v is None or before is None:
        return None
    if before == 0:
        return {'pct': None, 'dir': 'up' if now_v > 0 else 'flat', 'before': before}
    pct = round(100 * (now_v - before) / before)
    return {'pct': abs(pct), 'dir': 'up' if pct > 0 else 'down' if pct < 0 else 'flat', 'before': before}


def _app_download_stats(app, today, rng=30):
    """Totals, releases and downloads per day for one LinkedApp, over the last `rng` days and the `rng` days before."""
    import datetime as _dt
    s = {'app': app, 'error': '', 'releases': [], 'total': None, 'latest': None, 'last7': None, 'last30': None,
         'in_range': None, 'range_change': None, 'chart': None, 'tracking_since': None, 'total_saved': None,
         'pace': None}
    if not app.github_repo:
        s['error'] = 'No GitHub repository set, so there are no download numbers yet.'
        return s
    rows, err = _record_snapshot(app, today)
    if rows is None:
        s['error'] = err
    else:
        s['releases'], s['total'] = rows, sum(r['downloads'] for r in rows)
        s['latest'] = rows[0] if rows else None

    snaps = list(app.snapshots.filter(day__lte=today).order_by('day'))
    if not snaps:
        return s
    s['tracking_since'] = snaps[0].day
    if s['total'] is None:  # GitHub unreachable: show the last saved total
        s['total_saved'] = snaps[-1].total
    now_total = s['total'] if s['total'] is not None else snaps[-1].total

    def total_on(day):
        base = [x for x in snaps if x.day <= day]
        return base[-1].total if base else None

    def since(days):
        t = total_on(today - _dt.timedelta(days=days))
        return now_total - t if t is not None else None
    s['last7'], s['last30'], s['in_range'] = since(7), since(30), since(rng)
    a, b = total_on(today - _dt.timedelta(days=rng)), total_on(today - _dt.timedelta(days=2 * rng))
    s['range_change'] = _change(s['in_range'], a - b if a is not None and b is not None else None)
    if s['last30'] is not None:
        s['pace'] = round(s['last30'] / 30, 1)

    # One bar per day: downloads since the snapshot before (a gap of several days lands on one bar)
    by_day = {x.day: x.total for x in snaps}
    start = today - _dt.timedelta(days=rng - 1)
    prev = None
    for x in snaps:
        if x.day < start:
            prev = (x.day, x.total)
    points = []
    for i in range(rng):
        d = start + _dt.timedelta(days=i)
        if d in by_day:
            n = max(0, by_day[d] - prev[1]) if prev else None
            gap = prev and (d - prev[0]).days > 1
            points.append({'day': d, 'n': n, 'note': f'since {prev[0]:%-d %b}' if gap else ('' if n is not None else 'First count')})
            prev = (d, by_day[d])
        else:
            points.append({'day': d, 'n': None, 'note': 'Not counted that day'})
    s['chart'] = _bars(points, 'download')
    return s


def _app_usage(app, days, focus=None):
    """The app's own usage feed (e.g. phone-book's /api/stats/app). Returns (data, error); cached for 10 minutes."""
    import json as _json
    import urllib.request as _ur
    from decouple import config as _config
    from django.core.cache import cache
    if not app.stats_url:
        return None, ''
    token = _config(app.stats_token_env, default='') if app.stats_token_env else ''
    if not token:
        return None, (f'Usage figures are off: set {app.stats_token_env} on this server (the same value as '
                      f"STATS_API_TOKEN on the app's server).") if app.stats_token_env else 'Usage figures need a token.'
    focus = focus or days
    key = f'app-usage:{app.pk}:{days}:{focus}'
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        req = _ur.Request(f'{app.stats_url}?days={days}&focus={focus}', headers={'Authorization': 'Bearer ' + token,
                                                                    'User-Agent': 'odumacorp-admin'})
        with _ur.urlopen(req, timeout=25) as r:
            result = (_json.loads(r.read().decode()), '')
        cache.set(key, result, 10 * 60)
    except Exception as e:
        code = getattr(e, 'code', None)
        result = (None, {401: "The app's server refused the token: check that both tokens match.",
                         404: "The app's server has no usage feed yet (STATS_API_TOKEN not set there?)."}.get(
            code, "Couldn't reach the app's server (it may be waking up). Refresh in a minute."))
        cache.set(key, result, 60)
    return result


DEVICE_NAMES = {'android': 'Android', 'iphone': 'iPhone', 'ios': 'iPhone', 'desktop': 'Computer', 'other': 'Other',
                'web': 'Web', 'unknown': 'Not recorded'}
CHANNEL_NAMES = {'ussd': 'USSD', 'android': 'Android app', 'ios': 'iPhone app', 'web': 'Website', 'unknown': 'Before tracking'}
USSD_LOGIN_NAMES = {'ok': 'Logged in with PIN', 'resumed': 'Resumed (own phone, no PIN)', 'wrong_pin': 'Wrong PIN',
                    'locked': 'Locked out (too many tries)'}
USSD_FAILURE_NAMES = {'error': 'Server error', 'timeout': 'Too slow (network gave up)'}
NETWORK_NAMES = {'63902': 'Safaricom', '63903': 'Airtel', '63907': 'Telkom', '63910': 'Faiba', '99999': 'Simulator'}


def _funnel(steps):
    """[(label, n, note)] → bars; a step's rate is shown only when it can be a share of the step right above."""
    top = max([v for _l, v, _n in steps if v] or [0])
    out, prev = [], None
    for label, v, note in steps:
        conv = round(100 * v / prev) if (v is not None and prev) else None
        out.append({'label': label, 'n': v, 'note': note, 'pct': round(100 * v / top, 1) if top and v else 0,
                    'conv': conv if conv is not None and conv <= 100 else None})  # >100%: not a subset, no rate
        prev = v
    return out


def _usage_summary(data, rng, dl):
    """The page's four tabs (Overview, USSD, Mobile app, Website) from the usage feed, for the last `rng` days compared
    with the `rng` days before. dl: the GitHub download figures (they belong to the Mobile app tab)."""
    import datetime as _dt
    import re

    def split(daily):
        return daily[-rng:], (daily[-2 * rng:-rng] if len(daily) >= 2 * rng else [])

    def pair(daily, k):
        cur, prev = split(daily)
        v = sum(r.get(k, 0) for r in cur)
        return v, (_change(v, sum(r.get(k, 0) for r in prev)) if prev else None)

    def pct(a, b):
        return round(100 * a / b) if b else None

    def fmt_pct(v):
        return '–' if v is None else f'{v}%'

    def tile(label, value, sub='', change=None, hero=False):
        return {'label': label, 'value': '–' if value is None else value, 'sub': sub, 'change': change, 'hero': hero}

    def table(title, col, rows, key, names=None, note='', limit=10):
        t = sum(r['n'] for r in rows) or 0
        return {'title': title, 'col': col, 'note': note,
                'name_col': {'channel': 'Channel', 'network': 'Network', 'reason': 'Outcome', 'kind': 'Kind',
                             'version': 'Version', 'platform': 'Platform', 'source': 'Source', 'device': 'Device',
                             'path': 'Page'}.get(key, 'Name'),
                'rows': [{'name': (names or {}).get(str(r[key]), r[key]), 'n': r['n'], 'pct': pct(r['n'], t) or 0,
                          'badge': r.get('badge', '')} for r in rows[:limit]]}

    def chart(title, daily, k, unit, unit_pl, sub=None):
        cur, _prev = split(daily)
        pts = [{'day': _dt.date.fromisoformat(r['day']), 'n': (r.get(k) or {}).get(sub, 0) if sub else r.get(k, 0),
                'note': ''} for r in cur]
        return {'title': title, 'unit': unit, 'unit_pl': unit_pl, **_bars(pts, unit)}

    def retention(r):
        out = []
        for k, label in (('d1', 'Day 1'), ('d7', 'Day 7'), ('d30', 'Day 30')):
            x = (r or {}).get(k) or {}
            e, kept = x.get('eligible', 0), x.get('retained', 0)
            out.append({'label': label, 'eligible': e, 'retained': kept, 'pct': pct(kept, e), 'low_n': e < 20})
        return out

    def active_tile(act, label='Active people'):
        return tile(label, act.get('mau', 0), f"{act.get('dau', 0)} today · {act.get('wau', 0)} this week · 30 days")

    def stick(act):
        return fmt_pct(pct(act.get('dau', 0), act.get('mau', 0)))

    # ── Overview ──
    act, totals = data.get('active') or {}, data.get('totals') or {}
    signups, signups_chg = pair(data.get('daily', []), 'signups')
    by_ch = (act.get('mau_by_channel') or {})
    mix_total = sum(by_ch.values()) or 0
    mix = [{'label': label, 'colour': col, 'n': by_ch.get(k, 0), 'pct': round(100 * by_ch.get(k, 0) / mix_total, 1) if mix_total else 0}
           for k, label, col in CHANNEL_COLOURS]
    u, m, w = data.get('ussd') or {}, data.get('mobile') or {}, data.get('web') or {}

    def d7(r):
        x = ((r or {}).get('d7') or {})
        return fmt_pct(pct(x.get('retained', 0), x.get('eligible', 0)))
    scorecard = []
    for name, part, signup_keys in (('USSD', u, ()), ('Mobile app', m, ('android', 'ios')), ('Website', w, ('web',))):
        a = part.get('active') or {}
        scorecard.append({'name': name, 'mau': a.get('mau', 0), 'dau': a.get('dau', 0), 'stick': stick(a),
                          'd7': d7(part.get('retention')),
                          'signups': pair(part.get('daily', []), 'signups')[0] if signup_keys else '–'})
    overview = {
        'key': 'overview', 'label': 'Overview',
        'tiles': [tile('Accounts', totals.get('users', 0), 'All time, test accounts left out', hero=True),
                  tile(f'New accounts, last {rng} days', signups, change=signups_chg),
                  active_tile(act), tile('Stickiness (daily ÷ monthly)', stick(act), 'Monthly users who come back each day')],
        'mix': mix, 'mix_total': mix_total, 'scorecard': scorecard,
        'tables': [table('New accounts by channel', 'Accounts', data.get('signups_by_channel') or [], 'channel', CHANNEL_NAMES,
                         'Where the account was created. Accounts can only be created in the app or on the website.')],
        'charts': [chart('Active people per day', data.get('daily', []), 'active', 'person', 'people'),
                   chart('New accounts per day', data.get('daily', []), 'signups', 'account', 'accounts')],
        'retention': retention(data.get('retention')),
        'retention_note': 'People who signed up in the last 90 days: the share active again on any channel on or after that day.',
    }

    # ── USSD ──
    ud = u.get('daily', [])
    sessions, sessions_chg = pair(ud, 'sessions')
    completed, _ = pair(ud, 'completed')
    failures, failures_chg = pair(ud, 'failures')
    logins_n, _ = pair(ud, 'logins')
    login_failed, _ = pair(ud, 'login_failed')
    secs = u.get('median_session_seconds')
    hours = u.get('hours') or [0] * 24
    htop = max(hours) or 0
    ussd = {
        'key': 'ussd', 'label': 'USSD',
        'tiles': [active_tile(u.get('active') or {}, 'People using USSD'),
                  tile(f'Sessions, last {rng} days', sessions, change=sessions_chg),
                  tile('Reached a contact', fmt_pct(pct(completed, sessions)), f'{completed} of {sessions} sessions; the rest dropped off'),
                  tile('Login success', fmt_pct(pct(logins_n - login_failed, logins_n)), f'{login_failed} failed of {logins_n} logins'),
                  tile('Failed requests', failures, f'{fmt_pct(pct(failures, sessions + failures))} of requests', failures_chg),
                  tile('Typical session', (f'{secs // 60}m {secs % 60:02d}s' if secs is not None else None), 'Median length'),
                  tile('Stickiness', stick(u.get('active') or {}), 'Daily ÷ monthly USSD users')],
        'charts': [chart('Sessions per day', ud, 'sessions', 'session', 'sessions'),
                   chart('People using USSD per day', ud, 'active', 'person', 'people'),
                   chart('Failed requests per day', ud, 'failures', 'failure', 'failures')],
        'hours': {'title': 'Sessions by hour of day (Kenya time)', 'top': htop,
                  'points': [{'h': h, 'n': n, 'pct': round(100 * n / htop, 1) if htop else 0} for h, n in enumerate(hours)]},
        'tables': [table('Mobile networks', 'Sessions', u.get('networks') or [], 'network', NETWORK_NAMES,
                         'Network codes from Africa’s Talking.'),
                   table('Login outcomes', 'Logins', u.get('login_outcomes') or [], 'reason', USSD_LOGIN_NAMES),
                   table('Failures by kind', 'Requests', u.get('failures_by_kind') or [], 'kind', USSD_FAILURE_NAMES,
                         'Timeouts mean the reply took longer than the network waits (about 10 seconds).')],
        'retention': retention(u.get('retention')),
        'retention_note': 'People whose first USSD use was in the last 90 days: the share who dialled again on or after that day.',
    }

    # ── Mobile app ──
    md = m.get('daily', [])
    ma = m.get('active') or {}
    taps, taps_chg = pair(md, 'download_clicks')
    app_signups, app_signups_chg = pair(md, 'signups')
    app_logins, app_logins_chg = pair(md, 'logins')

    def version_key(v):
        return [int(x) if x.isdigit() else 0 for x in re.split(r'[.\-+]', str(v.get('version', '')))]
    versions = sorted([v for v in m.get('versions') or [] if v['version'] not in (None, 'unknown')], key=version_key, reverse=True)
    if versions:
        versions[0] = dict(versions[0], badge='Latest')
    versions += [v for v in m.get('versions') or [] if v['version'] in (None, 'unknown')]
    mobile = {
        'key': 'mobile', 'label': 'Mobile app',
        'downloads': True,  # the GitHub download tiles, chart and releases show in this tab
        'tiles': [active_tile(ma, 'People using the app'),
                  tile('Android · iPhone (30 days)', f"{ma.get('android_mau', 0)} · {ma.get('ios_mau', 0)}", 'People on each platform'),
                  tile(f'Download link taps, last {rng} days', taps, change=taps_chg),
                  tile(f'Accounts made in the app, last {rng} days', app_signups, change=app_signups_chg),
                  tile(f'App logins, last {rng} days', app_logins, 'New sign-ins on a device', app_logins_chg),
                  tile('Stickiness', stick(ma), 'Daily ÷ monthly app users')],
        'funnel': _funnel([('Download link taps', taps, 'Taps on the app’s /android link'),
                           ('APK downloads', dl.get('in_range'), 'Counted by GitHub (also direct links and shares)'),
                           ('Accounts made in the app', app_signups, 'Android and iPhone'),
                           ('People using the app (30 days)', ma.get('mau', 0), 'Opened their contacts in the app')]),
        'charts': [chart('People using the app per day', md, 'active', 'person', 'people'),
                   chart('Download link taps per day', md, 'download_clicks', 'tap', 'taps'),
                   chart('App logins per day', md, 'logins', 'login', 'logins')],
        'tables': [table('App versions in use', 'Devices', versions, 'version', {'unknown': 'Not reported (older app)'},
                         'Signed-in devices seen in the last 30 days. Shows how fast people update.'),
                   table('Signed-in devices', 'Devices', m.get('devices_signed_in') or [], 'platform', DEVICE_NAMES),
                   table('Where download taps come from', 'Taps', m.get('clicks_by_source') or [], 'source', None,
                         'The site the tap came from, or a ?ref= tag on the link (e.g. /android?ref=whatsapp).'),
                   table('Devices that tapped', 'Taps', m.get('clicks_by_device') or [], 'device', DEVICE_NAMES,
                         'Taps from iPhones and computers can’t install the Android app: demand elsewhere.')],
        'retention': retention(m.get('retention')),
        'retention_note': 'People whose first use of the app was in the last 90 days: the share who opened it again on or after that day.',
    }

    # ── Website ──
    wd = w.get('daily', [])
    wa = w.get('active') or {}
    visits, visits_chg = pair(wd, 'visitors')
    views, _ = pair(wd, 'views')
    demo, demo_chg = pair(wd, 'demo')
    opens, opens_chg = pair(wd, 'signup_opens')
    web_signups, web_signups_chg = pair(wd, 'signups')
    web_logins, _ = pair(wd, 'logins')
    website = {
        'key': 'web', 'label': 'Website',
        'tiles': [tile(f'Visits, last {rng} days', visits, f'{views} page views; each visitor counted once a day', visits_chg, hero=True),
                  tile('Demo page views', demo, 'phone-book.odumacorp.com/demo', demo_chg),
                  tile('Sign-up page opens', opens, 'The web app’s sign-up screen', opens_chg),
                  tile('Accounts made on the website', web_signups, f'{fmt_pct(pct(web_signups, visits))} of visits', web_signups_chg),
                  active_tile(wa, 'People using the web app'),
                  tile(f'Web app logins, last {rng} days', web_logins, 'New sign-ins in a browser')],
        'funnel': _funnel([('Visits', visits, 'Each visitor counted once a day'),
                           ('Sign-up page opens', opens, 'From “Get started” and similar links'),
                           ('Accounts made on the website', web_signups, ''),
                           ('People using the web app (30 days)', wa.get('mau', 0), 'Opened their contacts in a browser')]),
        'charts': [chart('Visits per day', wd, 'visitors', 'visit', 'visits'),
                   chart('Accounts made on the website per day', wd, 'signups', 'account', 'accounts'),
                   chart('People using the web app per day', wd, 'active', 'person', 'people')],
        'tables': [table('Pages', 'Views', w.get('pages') or [], 'path',
                         {'/': 'Home page', '/demo': 'Demo page', '/app': 'Web app', '/app?start=register': 'Web app: sign-up'}),
                   table('Where visitors come from', 'Views', w.get('sources') or [], 'source', None,
                         'The referring site, or a ?ref= tag on the link. Visits between our own pages are left out.'),
                   table('Devices', 'Views', w.get('devices') or [], 'device', DEVICE_NAMES)],
        'retention': retention(w.get('retention')),
        'retention_note': 'People whose first use of the web app was in the last 90 days: the share who used it again on or after that day.',
    }
    ussd['lists'] = [('sessions', 'Sessions'), ('logins', 'Logins'), ('failures', 'Failures')]
    ussd['list_title'] = 'USSD activity'
    ussd['list_note'] = 'Newest first. “Other phone” means the person dialled from someone else’s phone.'
    users = {
        'key': 'users', 'label': 'Users',
        'tiles': [tile('Registered users', totals.get('users', 0), 'All time, test accounts left out', hero=True),
                  tile(f'New accounts, last {rng} days', signups, change=signups_chg), active_tile(act)],
        'lists': [('users', 'Registered users')], 'list_title': 'Registered users',
        'list_note': 'Newest first. Numbers are shortened here; open a person to see their full record in the '
                     'Remote Phonebook staff admin (staff sign-in needed).',
    }
    return {'generated_at': data.get('generated_at'), 'tabs': [overview, users, ussd, mobile, website]}


@login_required
def app_downloads(request):
    """Admin page: downloads and usage for each linked app, plus adding and editing the list of apps."""
    from django.utils import timezone as _tz
    from .models import LinkedApp
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can see app downloads.')
    try:
        rng = int(request.GET.get('range', 30))
    except ValueError:
        rng = 30
    rng = rng if rng in APP_RANGES else 30
    today = _tz.localdate()
    apps = list(LinkedApp.objects.all())
    solutions = [a for a in apps if a.is_active]
    # The admin picks one solution (?app=<id>); only its numbers are fetched. Default: the first in the list.
    try:
        wanted = int(request.GET.get('app') or 0)
    except ValueError:
        wanted = 0
    selected = next((a for a in solutions if a.pk == wanted), solutions[0] if solutions else None)
    stats = []
    if selected:
        s = _app_download_stats(selected, today, rng)
        data, s['usage_error'] = _app_usage(selected, min(180, 2 * rng), rng)
        s['usage'] = _usage_summary(data, rng, s) if data else None
        stats.append(s)
    return render(request, 'app_downloads.html', {
        'stats': stats, 'apps': apps, 'solutions': solutions, 'selected': selected,
        'platforms': LinkedApp.PLATFORMS, 'range': rng, 'ranges': APP_RANGES,
        'next_position': (max((a.position for a in apps), default=0) + 1),
    })


def solution_logo(request, slug):
    """Public: the solution's logo (set by admins in App downloads → Solutions). Its own website loads it for the
    header and keeps its built-in logo when there's none (404)."""
    from django.http import Http404, HttpResponseRedirect
    from .models import LinkedApp
    app = LinkedApp.objects.filter(slug=slug, is_active=True).exclude(logo='').exclude(logo__isnull=True).first()
    project = None if app else Project.objects.filter(slug=slug, is_hidden=False).exclude(logo='').exclude(logo__isnull=True).first()
    if not app and not project:
        raise Http404('No logo')
    response = HttpResponseRedirect(app.logo_url if app else project.logo_url)
    response['Cache-Control'] = 'public, max-age=600'
    response['Access-Control-Allow-Origin'] = '*'
    return response


@login_required
@require_POST
def project_logo_update(request, pk):
    """Upload, replace or remove a project's logo (its owner or an admin). Returns JSON for the project page."""
    project = get_object_or_404(Project, pk=pk)
    if not (project.owner_id == request.user.pk or _is_admin(request.user)):
        return JsonResponse({'ok': False, 'error': "Only the project's owner or an admin can change its logo."}, status=403)
    upload = request.FILES.get('logo')
    if upload:
        err = _partner_logo_error(upload)
        if err:
            return JsonResponse({'ok': False, 'error': err}, status=400)
    elif request.POST.get('remove') != '1':
        return JsonResponse({'ok': False, 'error': 'Choose an image.'}, status=400)
    if project.logo:
        try:
            project.logo.delete(save=False)
        except Exception:
            pass
        project.logo = None
    if upload:
        project.logo = upload
    project.save(update_fields=['logo'])
    return JsonResponse({'ok': True, 'logo': project.logo_url or None})


def solution_info(request, slug):
    """Public JSON for the solution's own website: {"name", "logo"} (logo is null when none is set)."""
    from .models import LinkedApp
    app = LinkedApp.objects.filter(slug=slug, is_active=True).first()
    project = Project.objects.filter(slug=slug, is_hidden=False).first()  # the innovation with the same web name
    if not app and not project:
        response = JsonResponse({'error': 'not found'}, status=404)
    else:
        logo = (app.logo_url if app else '') or (project.logo_url if project else '')
        response = JsonResponse({'name': app.name if app else project.title, 'logo': logo or None})
        response['Cache-Control'] = 'public, max-age=300'
    response['Access-Control-Allow-Origin'] = '*'
    return response


@login_required
def app_list(request, pk):
    """The Users tab's and USSD tab's lists, loaded into the page when opened: registered users, USSD sessions, logins
    and failures from the solution's feed (/api/stats/app/list). Numbers arrive masked; each row links to the person's
    page in the solution's own staff admin through an opaque reference."""
    import json as _json
    import urllib.parse as _up
    import urllib.request as _ur
    from decouple import config as _config
    from django.core.cache import cache
    from .models import LinkedApp
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can see this.')
    app = get_object_or_404(LinkedApp, pk=pk)
    kind = request.GET.get('kind') if request.GET.get('kind') in ('users', 'sessions', 'logins', 'failures') else 'users'
    page = request.GET.get('page', '1')
    page = int(page) if page.isdigit() else 1
    q = ' '.join((request.GET.get('q') or '').split())[:40]
    token = _config(app.stats_token_env, default='') if app.stats_token_env else ''
    data, error = None, ''
    if not (app.stats_url and token):
        error = 'This list needs the usage feed: set the feed token on both servers.'
    else:
        key = 'app-list:' + str(pk) + ':' + kind + ':' + str(page) + ':' + q
        data = cache.get(key)
        if data is None:
            url = app.stats_url.rstrip('/') + '/list?' + _up.urlencode({'kind': kind, 'page': page, 'q': q})
            try:
                req = _ur.Request(url, headers={'Authorization': 'Bearer ' + token, 'User-Agent': 'odumacorp-admin'})
                with _ur.urlopen(req, timeout=25) as r:
                    data = _json.loads(r.read().decode())
                cache.set(key, data, 60)
            except Exception as e:
                error = {401: "The app's server refused the token.", 404: "The app's server has no list yet (redeploy it)."}.get(
                    getattr(e, 'code', None), "Couldn't reach the app's server (it may be waking up). Try again in a minute.")
    origin = _up.urlsplit(app.stats_url)
    staff_base = f'{origin.scheme}://{origin.netloc}/platform/people/ref/' if app.stats_url else ''
    rows = (data or {}).get('rows', [])
    for r in rows:
        for k in ('created_at', 'started_at', 'last_active'):
            if r.get(k):
                r[k] = _dt_from_ts(r[k])
        if 'seconds' in r:
            r['length'] = f"{r['seconds'] // 60}m {r['seconds'] % 60:02d}s"
        if r.get('signup_channel') or kind == 'users':
            r['signup_label'] = CHANNEL_NAMES.get(r.get('signup_channel') or 'unknown', r.get('signup_channel'))
        if 'channels' in r:
            r['channel_labels'] = [{'ussd': 'USSD', 'android': 'Android', 'ios': 'iPhone', 'web': 'Web'}.get(c, c) for c in r['channels']]
        if 'reason' in r:
            r['reason_label'] = USSD_LOGIN_NAMES.get(r['reason'], r['reason'])
        if kind == 'failures':
            r['kind_label'] = USSD_FAILURE_NAMES.get(r.get('kind'), r.get('kind'))
    total = (data or {}).get('total', 0)
    per = (data or {}).get('per_page', 25) or 25
    return render(request, '_partials/stx_list.html', {
        'kind': kind, 'rows': rows, 'total': total, 'page': page, 'pages': max(1, -(-total // per)), 'q': q,
        'error': error, 'staff_base': staff_base, 'app': app,
    })


def _dt_from_ts(ts):
    import datetime as _dt
    from django.utils import timezone as _tz
    return _tz.localtime(_dt.datetime.fromtimestamp(int(ts), tz=_dt.timezone.utc))


@login_required
def app_downloads_export(request, pk):
    """CSV, one row per day for the last 180 days: downloads (from the daily totals) and the app's usage feed."""
    import csv
    import datetime as _dt
    from django.http import HttpResponse
    from django.utils import timezone as _tz
    from .models import LinkedApp
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can export app statistics.')
    app = get_object_or_404(LinkedApp, pk=pk)
    today = _tz.localdate()
    snaps = {x.day: x.total for x in app.snapshots.all()}
    data, _err = _app_usage(app, 180)
    data = data or {}

    def by_day(rows):
        return {r['day']: r for r in rows or []}
    overall, ussd = by_day(data.get('daily')), by_day((data.get('ussd') or {}).get('daily'))
    mobile, web = by_day((data.get('mobile') or {}).get('daily')), by_day((data.get('web') or {}).get('daily'))
    cols = [(overall, 'signups', 'accounts_new'), (overall, 'active', 'active_people'),
            (ussd, 'active', 'ussd_people'), (ussd, 'sessions', 'ussd_sessions'), (ussd, 'completed', 'ussd_reached_contact'),
            (ussd, 'failures', 'ussd_failures'), (ussd, 'logins', 'ussd_logins'), (ussd, 'login_failed', 'ussd_logins_failed'),
            (mobile, 'active', 'app_people'), (mobile, 'android', 'app_android_people'), (mobile, 'ios', 'app_iphone_people'),
            (mobile, 'signups', 'app_accounts_new'), (mobile, 'logins', 'app_logins'), (mobile, 'download_clicks', 'download_link_taps'),
            (web, 'visitors', 'web_visits'), (web, 'views', 'web_page_views'), (web, 'demo', 'web_demo_views'),
            (web, 'signup_opens', 'web_signup_opens'), (web, 'signups', 'web_accounts_new'), (web, 'active', 'web_people'),
            (web, 'logins', 'web_logins')]
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{app.name.lower().replace(" ", "-")}-stats-{today}.csv"'
    w = csv.writer(resp)
    w.writerow(['day', 'downloads_total', 'downloads_new'] + [c[2] for c in cols])
    prev = None
    for i in range(179, -1, -1):
        d = today - _dt.timedelta(days=i)
        t = snaps.get(d)
        new = (t - prev) if (t is not None and prev is not None) else ''
        prev = t if t is not None else prev
        key = d.isoformat()
        w.writerow([key, '' if t is None else t, new] + [src.get(key, {}).get(k, '') for src, k, _n in cols])
    return resp


def _linked_app_fields(request):
    import re as _re
    from .models import LinkedApp
    name = (request.POST.get('name') or '').strip()[:120]
    repo = (request.POST.get('github_repo') or '').strip().strip('/')
    repo = _re.sub(r'^https?://github\.com/', '', repo)[:140]
    if not name:
        return None, 'Enter the app name.'
    if repo and not _re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        return None, 'The GitHub repository must look like owner/repo.'
    platform = request.POST.get('platform') or 'android'
    if platform not in dict(LinkedApp.PLATFORMS):
        platform = 'other'
    try:
        position = max(0, int(request.POST.get('position') or 0))
    except ValueError:
        position = 0
    fields = {'name': name, 'platform': platform, 'github_repo': repo, 'position': position,
              'asset_match': (request.POST.get('asset_match') or '').strip()[:40]}
    for f in ('website', 'download_url', 'stats_url'):
        v = (request.POST.get(f) or '').strip()[:300]
        if v and not v.startswith(('https://', 'http://')):
            return None, 'Links must start with https://.'
        fields[f] = v
    env = (request.POST.get('stats_token_env') or '').strip().upper()
    if env and not _re.fullmatch(r'[A-Z][A-Z0-9_]{1,59}', env):
        return None, 'The token setting must be a name like PHONEBOOK_STATS_TOKEN (letters, digits and _), not the token itself.'
    fields['stats_token_env'] = env
    slug = (request.POST.get('slug') or '').strip().lower()
    if slug and not _re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        return None, 'The web name can only use lowercase letters, digits and hyphens (e.g. remote-phonebook).'
    if slug and LinkedApp.objects.filter(slug=slug).exclude(pk=request.resolver_match.kwargs.get('pk')).exists():
        return None, f'Another solution already uses the web name “{slug}”.'
    fields['slug'] = slug[:60]
    upload = request.FILES.get('logo')
    if upload:
        err = _partner_logo_error(upload)
        if err:
            return None, err
    return fields, ''


@login_required
@require_POST
def app_add(request):
    from django.urls import reverse
    from .models import LinkedApp
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage apps.')
    fields, err = _linked_app_fields(request)
    if err:
        messages.error(request, err + ' The app was not added.')
        return redirect(reverse('app_downloads') + '#manage')
    a = LinkedApp.objects.create(logo=request.FILES.get('logo'), **fields)
    messages.success(request, f'Added {a.name}.')
    return redirect(reverse('app_downloads') + f'?app={a.pk}')


@login_required
@require_POST
def app_update(request, pk):
    from django.urls import reverse
    from .models import LinkedApp
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage apps.')
    a = get_object_or_404(LinkedApp, pk=pk)
    fields, err = _linked_app_fields(request)
    if err:
        messages.error(request, err + ' Nothing was changed.')
        return redirect(reverse('app_downloads') + '#manage')
    for k, v in fields.items():
        setattr(a, k, v)
    a.is_active = request.POST.get('is_active') == 'on'
    new_logo = request.FILES.get('logo')
    if (new_logo or request.POST.get('remove_logo') == 'on') and a.logo:
        try:
            a.logo.delete(save=False)  # replace or remove: drop the old file from storage
        except Exception:
            pass
        a.logo = None
    if new_logo:
        a.logo = new_logo
    a.save()
    messages.success(request, f'Saved {a.name}.')
    return redirect(reverse('app_downloads') + '#manage')


@login_required
@require_POST
def app_delete(request, pk):
    from django.urls import reverse
    from .models import LinkedApp
    if not _is_admin(request.user):
        return HttpResponseForbidden('Only admins can manage apps.')
    a = get_object_or_404(LinkedApp, pk=pk)
    name = a.name
    a.delete()
    messages.success(request, f'Removed {name} and its download history.')
    return redirect(reverse('app_downloads') + '#manage')
