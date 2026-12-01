-- Run only after applying the chat migration in the Supabase SQL Editor.
-- Django accesses these tables through its trusted server-side database role.
-- The browser must use the Django API, never Supabase table access.

ALTER TABLE public.chat_conversation ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_message ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_chatpreference ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE
    public.chat_conversation,
    public.chat_message,
    public.chat_chatpreference
FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE
    public.chat_conversation_id_seq,
    public.chat_message_id_seq,
    public.chat_chatpreference_id_seq
FROM PUBLIC, anon, authenticated;
