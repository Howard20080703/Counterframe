import unittest
from email.message import Message
from io import BytesIO
from unittest.mock import Mock, patch

import youtube_channel as yt


class ChannelResolutionTests(unittest.TestCase):
    channel = "UC" + "a" * 22

    def test_youtube_share_links(self):
        for raw in ("@雨天", "youtube.com/@雨天", "https://www.youtube.com/@%E9%9B%A8%E5%A4%A9",
                    "https://m.youtube.com/@雨天/videos?si=example", "/@雨天/"):
            with self.subTest(raw=raw):
                self.assertEqual(yt.channel_reference(raw), "@雨天")
        with patch.object(yt, "https_connection") as network:
            self.assertEqual(yt.resolve("https://studio.youtube.com/channel/" + self.channel), self.channel)
            network.assert_not_called()

    def test_public_lookup_uses_channel_link_only(self):
        response = Mock(status=200, headers=Message())
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        page = (f'<script>var decoy=\'<link rel="canonical" href="https://www.youtube.com/channel/UC{"z"*22}">\';</script>'
                + " " * 66000 + f'<link href="https://www.youtube.com/channel/{self.channel}" rel="canonical">')
        response.read.side_effect = BytesIO(page.encode()).read
        with patch.object(yt, "https_connection") as network:
            conn = network.return_value
            conn.getresponse.return_value = response
            self.assertEqual(yt.resolve("youtube.com/@雨天?si=private"), self.channel)
            network.assert_called_once_with("www.youtube.com")
            self.assertEqual(conn.request.call_args.args, ("GET", "/@%E9%9B%A8%E5%A4%A9"))
            conn.close.assert_called_once()

    def test_rejects_unrelated_urls(self):
        with patch.object(yt, "https_connection") as network:
            for raw in ("https://example.org/@雨天", "https://www.youtube.com/watch?v=abc",
                        "https://www.youtube.com/@a%2Fb", "https://user@www.youtube.com/@a"):
                with self.subTest(raw=raw), self.assertRaises(yt.ChannelError):
                    yt.resolve(raw)
            network.assert_not_called()
