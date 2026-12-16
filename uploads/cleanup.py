"""
Deleting uploaded files when a client or a plan is deleted.

Deleting a client or plan automatically deletes their bookings, teams and jobs
(on_delete=CASCADE), but the video FILES on disk must be removed by us.
"""

from editing.models import EditJob
from teams.models import ShootTeam


def delete_plans_and_files(plans):
    """Delete the given plans (a queryset) and every video file that belongs to them."""
    teams = ShootTeam.objects.filter(plan__in=plans).select_related("raw_file")
    jobs = EditJob.objects.filter(team__plan__in=plans).select_related("edited_file")

    # Remember the files BEFORE deleting, because the teams and jobs will be gone after
    files = [team.raw_file for team in teams if team.raw_file]
    files += [job.edited_file for job in jobs if job.edited_file]

    plans.delete()  # also deletes bookings, teams, members, jobs and reviews

    for uploaded_file in files:
        uploaded_file.remove()
