"""Research workspace, task, report and export tests."""

import os
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from . import service
from .models import ResearchReport, ResearchTask, ResearchWorkspace
from .planner import build_plan, normalise_budget, normalise_plan, PlanError


SYNTHETIC_CHUNKS = [{
    'id': 'chunk-1',
    'text': 'Say, He is Allah, the One',
    'distance': 0.1,
    'metadata': {
        'source_tag': 'Q 112:1',
        'corpus': 'quran',
        'surah': 112,
        'ayah': 1,
        'text_ar': 'قُلْ هُوَ اللَّهُ أَحَدٌ',
        'text_en': 'Say, He is Allah, the One',
    },
}]


def make_user(email):
    return get_user_model().objects.create_user(username=email, email=email, password='pass-12345')


class PlannerTests(TestCase):
    def test_plan_is_bounded_and_editable(self):
        budget = normalise_budget({'max_subquestions': 2, 'max_seconds': 60})
        plan = build_plan('What does the Quran say about patience?', budget)
        self.assertEqual(len(plan['sub_questions']), 2)
        self.assertTrue(plan['approval_required'])
        self.assertEqual(plan['limits']['max_seconds'], 60)

    def test_hard_caps_and_validation(self):
        budget = normalise_budget({'max_seconds': 9999})
        self.assertEqual(budget['max_seconds'], 300)
        with self.assertRaises(PlanError):
            normalise_budget({'max_llm_calls': -1})
        with self.assertRaises(PlanError):
            normalise_plan({'sub_questions': ['a', 'b', 'c', 'd', 'e', 'f', 'g']},
                           question='q', budget={'max_subquestions': 2})
        with self.assertRaises(PlanError):
            normalise_plan({'sub_questions': []}, question='q')


@override_settings(RESEARCH_RUN_INLINE=True)
class TaskExecutionTests(TestCase):
    def setUp(self):
        self.user = make_user('researcher@example.com')
        self.workspace = ResearchWorkspace.objects.create(
            user=self.user, title='Tawhid', question='What does the Quran say about Allah being One?',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _create_task(self):
        response = self.client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/tasks/',
            {'question': 'What does the Quran say about Allah being One?', 'budget': {'max_llm_calls': 2}},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_task_creation_shows_plan_and_steps(self):
        task = self._create_task()
        self.assertEqual(task['status'], 'awaiting_plan')
        self.assertEqual(len(task['plan']['sub_questions']), 3)
        self.assertEqual(len(task['steps']), 6)
        self.assertTrue(all(step['status'] == 'pending' for step in task['steps']))

    def test_plan_edit_moves_task_to_ready(self):
        task = self._create_task()
        response = self.client.patch(
            f'/api/v1/research/workspaces/{self.workspace.id}/tasks/{task["id"]}/',
            {'plan': {'scope': 'Quran only', 'sub_questions': ['What is tawhid in the Quran?']}},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ready')
        self.assertEqual(response.json()['plan']['sub_questions'], ['What is tawhid in the Quran?'])

    @patch.dict(os.environ, {'CLAIM_VERIFICATION_ENABLED': 'false'})
    @patch('generation.llm_service.generate', return_value='Allah is described as One [Q 112:1].')
    @patch('research.service._retrieve', return_value=SYNTHETIC_CHUNKS)
    def test_run_produces_sources_steps_and_report(self, _retrieve, _generate):
        task = self._create_task()
        response = self.client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/tasks/{task["id"]}/start/',
        )
        self.assertEqual(response.status_code, 202)
        body = response.json()
        self.assertEqual(body['status'], 'completed')
        self.assertEqual(body['usage']['sources'], 1)
        self.assertTrue(all(step['status'] == 'completed' for step in body['steps']))
        self.assertIn('Q 112:1', body['result']['draft'])
        report = ResearchReport.objects.get(task_id=task['id'])
        self.assertIn('قُلْ هُوَ اللَّهُ أَحَدٌ', report.content_md)
        self.assertIn('Q 112:1', report.content_md)
        self.assertIn('Evidence limitations', report.content_md)
        self.assertTrue(self.workspace.sources.filter(reference='Q 112:1').exists())

    def test_cancel_stops_task(self):
        task = self._create_task()
        response = self.client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/tasks/{task["id"]}/cancel/',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'cancelled')

    def test_only_owner_can_start(self):
        task = self._create_task()
        other = make_user('other@example.com')
        self.workspace.shared_with.add(other)
        client = APIClient()
        client.force_authenticate(other)
        response = client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/tasks/{task["id"]}/start/',
        )
        self.assertEqual(response.status_code, 403)


class OwnershipTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner@example.com')
        self.other = make_user('other@example.com')
        self.workspace = ResearchWorkspace.objects.create(user=self.owner, title='Private')
        self.owner_client = APIClient()
        self.owner_client.force_authenticate(self.owner)
        self.other_client = APIClient()
        self.other_client.force_authenticate(self.other)

    def test_private_workspace_is_hidden_from_other_users(self):
        response = self.other_client.get(f'/api/v1/research/workspaces/{self.workspace.id}/')
        self.assertEqual(response.status_code, 404)
        response = self.other_client.patch(
            f'/api/v1/research/workspaces/{self.workspace.id}/', {'title': 'Stolen'}, format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_sharing_grants_read_but_not_write(self):
        response = self.owner_client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/share/',
            {'email': 'other@example.com', 'action': 'add'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['visibility'], 'shared')
        self.assertEqual(
            self.other_client.get(f'/api/v1/research/workspaces/{self.workspace.id}/').status_code, 200,
        )
        self.assertEqual(
            self.other_client.patch(
                f'/api/v1/research/workspaces/{self.workspace.id}/', {'title': 'Nope'}, format='json',
            ).status_code, 403,
        )
        self.assertEqual(
            self.other_client.post(
                f'/api/v1/research/workspaces/{self.workspace.id}/tasks/',
                {'question': 'A valid research question'}, format='json',
            ).status_code, 403,
        )

    def test_publish_is_explicit(self):
        response = self.owner_client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/publish/',
            {'published': True}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['visibility'], 'public')
        self.assertIsNotNone(response.json()['published_at'])
        response = self.owner_client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/publish/',
            {'published': False}, format='json',
        )
        self.assertEqual(response.json()['visibility'], 'private')
        self.assertIsNone(response.json()['published_at'])

    def test_sources_and_notes_are_scoped_to_the_workspace(self):
        source = self.owner_client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/sources/',
            {'kind': 'quran', 'label': 'Quran 112:1', 'reference': 'Q 112:1', 'snippet': 'قل هو الله أحد'},
            format='json',
        )
        self.assertEqual(source.status_code, 201)
        note = self.owner_client.post(
            f'/api/v1/research/workspaces/{self.workspace.id}/notes/',
            {'note': 'Key verse', 'source_key': 'quran:112:1', 'tags': ['tawhid']}, format='json',
        )
        self.assertEqual(note.status_code, 201)
        other_workspace = ResearchWorkspace.objects.create(user=self.owner, title='Other')
        response = self.owner_client.post(
            f'/api/v1/research/workspaces/{other_workspace.id}/notes/',
            {'note': 'Cross-workspace', 'source': str(source.json()['id'])}, format='json',
        )
        self.assertEqual(response.status_code, 400)


@override_settings(RESEARCH_RUN_INLINE=True)
class ReportExportTests(TestCase):
    def setUp(self):
        self.user = make_user('exporter@example.com')
        self.workspace = ResearchWorkspace.objects.create(user=self.user, title='Tawhid report')
        self.task = ResearchTask.objects.create(
            workspace=self.workspace, created_by=self.user, question='What does the Quran say?',
            status=ResearchTask.Status.COMPLETED,
            result={
                'draft': 'Allah is One [Q 112:1].',
                'draft_mode': 'model',
                'evidence': [{
                    'reference': 'Q 112:1', 'kind': 'quran',
                    'text_ar': 'قُلْ هُوَ اللَّهُ أَحَدٌ',
                    'text_en': 'Say, He is Allah, the One', 'metadata': {},
                }],
                'comparison': {'note': service.COMPARISON_NOTE,
                               'groups': [{'source': 'Quran', 'provenance': 'retrieved_source',
                                           'passages': [{'reference': 'Q 112:1',
                                                         'text_ar': 'قُلْ هُوَ اللَّهُ أَحَدٌ',
                                                         'text_en': 'Say, He is Allah, the One'}]}]},
                'audit': {'checked': False, 'citations': ['[Q 112:1]'], 'unknown_citations': [],
                          'unsupported_claims': [], 'uncited_sentences': [],
                          'limitations': ['No citation issues detected.']},
            },
        )
        self.report = service.build_report(self.task)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_markdown_export_preserves_arabic_and_references(self):
        response = self.client.get(
            f'/api/v1/research/reports/{self.workspace.id}/{self.report.id}/export/?format=md',
        )
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('قُلْ هُوَ اللَّهُ أَحَدٌ', content)
        self.assertIn('Q 112:1', content)
        self.assertIn('AI-assisted', content)

    def test_docx_and_pdf_exports(self):
        docx_response = self.client.get(
            f'/api/v1/research/reports/{self.workspace.id}/{self.report.id}/export/?format=docx',
        )
        self.assertEqual(docx_response.status_code, 200)
        self.assertTrue(b''.join(docx_response.streaming_content).startswith(b'PK'))

        pdf_response = self.client.get(
            f'/api/v1/research/reports/{self.workspace.id}/{self.report.id}/export/?format=pdf',
        )
        self.assertIn(pdf_response.status_code, (200, 503))
        if pdf_response.status_code == 200:
            self.assertTrue(b''.join(pdf_response.streaming_content).startswith(b'%PDF'))

    def test_report_can_be_edited_and_is_marked(self):
        response = self.client.patch(
            f'/api/v1/research/reports/{self.workspace.id}/{self.report.id}/',
            {'content_md': '# Edited report\n\nAllah is One [Q 112:1].'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['edited'])
        self.assertIn('Edited report', response.json()['content_md'])

    def test_other_user_cannot_export(self):
        other = make_user('intruder@example.com')
        client = APIClient()
        client.force_authenticate(other)
        response = client.get(
            f'/api/v1/research/reports/{self.workspace.id}/{self.report.id}/export/?format=md',
        )
        self.assertIn(response.status_code, (403, 404))


class AuditTests(TestCase):
    def test_unknown_and_uncited_claims_are_flagged(self):
        rows = service.evidence_rows(SYNTHETIC_CHUNKS)
        usage = {'llm_calls': 0}
        with patch.dict(os.environ, {'CLAIM_VERIFICATION_ENABLED': 'false'}):
            audit = service._audit_draft(
                'Allah is One [Q 112:1]. The universe has always existed without any beginning. '
                'This is stated in [Q 99:99].',
                rows, {'max_llm_calls': 2, 'max_seconds': 60}, usage, time.monotonic(),
            )
        self.assertIn('[Q 99:99]', audit['unknown_citations'])
        self.assertTrue(audit['uncited_sentences'])
        self.assertTrue(any('not in the retrieved evidence' in item for item in audit['limitations']))
        self.assertFalse(audit['checked'])

    def test_comparison_groups_sources_without_claiming_consensus(self):
        rows = service.evidence_rows(SYNTHETIC_CHUNKS)
        groups = service._group_by_source(rows)
        self.assertEqual(groups[0]['source'], 'Quran passages')
        self.assertIn('does not establish consensus', service.COMPARISON_NOTE)