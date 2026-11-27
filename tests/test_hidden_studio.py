import unittest
from unittest.mock import Mock

import hidden_studio as studio

CHANNEL = "UC" + "a" * 22


class HiddenStudioTests(unittest.TestCase):
    def test_only_exact_official_channel_overlay_can_be_read(self):
        url = studio.studio_url(CHANNEL)
        self.assertEqual(studio.page_status(url, CHANNEL), "counter")
        for other in (url.replace("https:", "http:"), url.replace("studio.", "test."),
                      url.replace("studio.", "example.org@studio."),
                      url.replace(CHANNEL, "UC" + "b" * 22), url + "&entity_id=" + CHANNEL,
                      url.replace("SUBSCRIBERS", "VIEWS"), url.replace("explore?", "overview?")):
            with self.subTest(other=other):
                self.assertEqual(studio.page_status(other, CHANNEL), "waiting")
        self.assertEqual(studio.page_status("https://accounts.google.com/signin/v2", CHANNEL), "signin")
        self.assertEqual(studio.page_status("https://accounts.google.com.example.org/", CHANNEL), "waiting")

    def test_signed_out_redirect_never_reads_login_dom(self):
        pipe = Mock()
        pipe.call.side_effect = [{"targetId": "t"}, {"sessionId": "s"}, {},
                                 {"targetInfo": {"url": "https://accounts.google.com/signin"}}]
        stop = Mock()
        stop.is_set.return_value = False
        emit = Mock()
        self.assertEqual(studio._observe(pipe, CHANNEL, emit, stop), "signin")
        self.assertNotIn("Runtime.evaluate", [call.args[0] for call in pipe.call.call_args_list])
        emit.assert_not_called()

    def test_official_browser_notice_stops_before_retry_or_count(self):
        pipe = Mock()
        pipe.call.side_effect = [{"targetId": "t"}, {"sessionId": "s"}, {},
                                 {"targetInfo": {"url": studio.studio_url(CHANNEL)}},
                                 {"result": {"value": "unsupported"}}]
        stop = Mock()
        stop.is_set.return_value = False
        emit = Mock()
        self.assertEqual(studio._observe(pipe, CHANNEL, emit, stop), "unsupported")
        self.assertEqual(sum(call.args[0] == "Page.navigate" for call in pipe.call.call_args_list), 1)
        emit.assert_not_called()

    def test_compatibility_link_must_preserve_channel_and_every_query_parameter(self):
        url = studio.studio_url(CHANNEL)
        link = url + "&approve_browser_access=offered-value"
        self.assertTrue(studio.is_studio_continuation(url, link, CHANNEL))
        for other in (None, url, link.replace("studio.", "notstudio."),
                      link.replace(CHANNEL, "UC" + "b" * 22),
                      link.replace("hub_overview", "tab-overview/period-default"),
                      link.replace("4_weeks", "another_period"), link + "&action=other",
                      link + "&approve_browser_access=x", link + "#elsewhere"):
            with self.subTest(other=other):
                self.assertFalse(studio.is_studio_continuation(url, other, CHANNEL))

    def test_compatibility_choice_navigates_existing_target_once(self):
        url = studio.studio_url(CHANNEL)
        offered = url + "&approve_browser_access=site-provided"
        choice = {"result": {"value": {"continueToStudio": offered}}}
        pipe = Mock()
        pipe.call.side_effect = [{"targetId": "t"}, {"sessionId": "s"}, {},
                                 {"targetInfo": {"url": url}}, choice, {},
                                 {"targetInfo": {"url": offered}}, choice]
        stop = Mock()
        stop.is_set.return_value = False
        events = []
        self.assertEqual(studio._observe(pipe, CHANNEL, events.append, stop), "unsupported")
        moves = [call.args[1:3] for call in pipe.call.call_args_list if call.args[0] == "Page.navigate"]
        self.assertEqual(moves, [({"url": url}, "s"), ({"url": offered}, "s")])
        self.assertEqual(events, [{"status": "waiting"}])

    def test_live_digits_need_two_matching_samples_and_reset_on_navigation(self):
        official = studio.studio_url(CHANNEL)
        other = studio.studio_url("UC" + "b" * 22)
        reading = {"targetInfo": {"url": official}}
        def value(count):
            return {"result": {"value": count}}
        pipe = Mock()
        pipe.call.side_effect = [
            {"targetId": "t"}, {"sessionId": "s"}, {}, reading, value("10359"),
            reading, value("10359"), reading, value("10360"), reading, value("10360"),
            {"targetInfo": {"url": other}}, reading, value("10360"),
            {"targetInfo": {"url": "https://accounts.google.com/signin"}},
        ]
        stop = Mock()
        stop.is_set.return_value = False
        events = []
        self.assertEqual(studio._observe(pipe, CHANNEL, events.append, stop), "signin")
        self.assertEqual(events, [{"status": "unstable"}, {"status": "live", "count": "10359"},
                                  {"status": "unstable"}, {"status": "live", "count": "10360"},
                                  {"status": "waiting"}, {"status": "unstable"}])
