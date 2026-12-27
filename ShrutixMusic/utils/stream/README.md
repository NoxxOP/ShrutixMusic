# stream

Queue state, autoplay recommendation, history, and stream startup helpers.

## Files

| File | Description |
| --- | --- |
| `autoclear.py` | Removes temporary downloaded files once tracks leave the queue. |
| `autoplay.py` | Fetches, prefetches, and queues related tracks when autoplay is enabled. |
| `history.py` | Tracks recently played YouTube IDs per chat (up to 30) to avoid repeats. |
| `queue.py` | Inserts audio/video/index entries into the in-memory `db` queue (`put_queue`, `put_queue_index`). |
| `seed.py` | Stores the latest seed video ID per chat for autoplay lookups. |
| `stream.py` | Core stream dispatcher handling single tracks, playlists, live streams, Telegram files, and SoundCloud. |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
