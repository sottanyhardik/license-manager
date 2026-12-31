from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.tasks.models import Task


class TaskModelTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="task-user", password="Pass12345!")

    def test_mark_completed_sets_status_and_timestamp(self):
        task = Task.objects.create(title="Follow up", assigned_to=self.user)

        task.mark_completed()

        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_COMPLETED)
        self.assertIsNotNone(task.completed_on)

    def test_mark_rejected_sets_user_and_reason(self):
        task = Task.objects.create(title="Review file", assigned_to=self.user)

        task.mark_rejected(by_user=self.user, reason="Duplicate")

        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_REJECTED)
        self.assertEqual(task.rejected_by, self.user)
        self.assertEqual(task.rejection_reason, "Duplicate")


class TaskCreatorAccessTests(TestCase):
    """DEF-007: the creator of a task assigned to someone else keeps access to it."""

    def setUp(self):
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        User = get_user_model()

        def client(user):
            c = APIClient()
            c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
            return c

        self.creator = User.objects.create_user(username="t-creator", password="Pass12345!")
        self.assignee = User.objects.create_user(username="t-assignee", password="Pass12345!")
        self.stranger = User.objects.create_user(username="t-stranger", password="Pass12345!")
        self.creator_c, self.assignee_c, self.stranger_c = map(client, (self.creator, self.assignee, self.stranger))
        response = self.creator_c.post("/api/tasks/", {"title": "Chase invoice", "assigned_to": self.assignee.id}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.task_id = response.data["id"]

    def test_created_by_is_the_requesting_user_and_cannot_be_spoofed(self):
        self.assertEqual(Task.objects.get(pk=self.task_id).created_by, self.creator)
        spoof = self.creator_c.post(
            "/api/tasks/", {"title": "x", "created_by": self.stranger.id}, format="json")
        self.assertEqual(Task.objects.get(pk=spoof.data["id"]).created_by, self.creator)

    def test_creator_can_list_read_edit_and_delete_a_task_assigned_to_someone_else(self):
        listed = self.creator_c.get("/api/tasks/").data
        ids = [t["id"] for t in (listed["results"] if isinstance(listed, dict) else listed)]
        self.assertIn(self.task_id, ids)
        url = f"/api/tasks/{self.task_id}/"
        self.assertEqual(self.creator_c.get(url).status_code, 200)
        self.assertEqual(self.creator_c.patch(url, {"title": "Chase invoice 2"}, format="json").status_code, 200)
        self.assertEqual(self.creator_c.delete(url).status_code, 204)

    def test_assignee_scoping_is_unchanged(self):
        url = f"/api/tasks/{self.task_id}/"
        self.assertEqual(self.assignee_c.get(url).status_code, 200)
        self.assertEqual(self.assignee_c.patch(url, {"title": "by assignee"}, format="json").status_code, 200)
        # Only the creator (or a superuser) may delete.
        self.assertEqual(self.assignee_c.delete(url).status_code, 403)

    def test_stranger_still_cannot_see_or_touch_the_task(self):
        url = f"/api/tasks/{self.task_id}/"
        self.assertEqual(self.stranger_c.get(url).status_code, 404)
        self.assertEqual(self.stranger_c.patch(url, {"title": "x"}, format="json").status_code, 404)
        self.assertEqual(self.stranger_c.delete(url).status_code, 404)
        listed = self.stranger_c.get("/api/tasks/").data
        self.assertEqual(len(listed["results"] if isinstance(listed, dict) else listed), 0)
