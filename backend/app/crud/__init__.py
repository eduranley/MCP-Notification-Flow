from app.crud.notification_embedding import (
    get_embedding_by_notification_id,
    list_embeddings_by_channel,
    upsert_notification_embedding,
)
from app.crud.channel_config import get_user_channel_config, upsert_user_channel_config
from app.crud.notification import (
    create_delivery_log,
    create_notification,
    delete_notification,
    get_notification,
    list_channel_delivery_history,
    list_due_notifications,
    list_notifications,
    set_notification_status,
    update_notification,
)
from app.crud.refresh_token import (
    create_refresh_token_record,
    get_refresh_token_by_hash,
    revoke_all_user_refresh_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.crud.user import (
    authenticate,
    create_user,
    get_user_by_email,
    get_user_by_id,
    update_user,
)

__all__ = [
    "authenticate",
    "create_delivery_log",
    "create_notification",
    "create_refresh_token_record",
    "create_user",
    "delete_notification",
    "get_embedding_by_notification_id",
    "get_notification",
    "get_refresh_token_by_hash",
    "get_user_by_email",
    "get_user_by_id",
    "get_user_channel_config",
    "list_embeddings_by_channel",
    "list_channel_delivery_history",
    "list_due_notifications",
    "list_notifications",
    "revoke_all_user_refresh_tokens",
    "revoke_refresh_token",
    "rotate_refresh_token",
    "set_notification_status",
    "update_notification",
    "update_user",
    "upsert_notification_embedding",
    "upsert_user_channel_config",
]
