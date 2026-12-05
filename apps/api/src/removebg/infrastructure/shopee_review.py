def normalize_shopee_rating(rating):
    """Keep the scraper's field names compatible with both Shopee response formats."""
    normalized = dict(rating)
    if rating.get("cmtid"):
        normalized["cmmtid"] = rating["cmtid"]
    if rating.get("ItemRatingReply"):
        normalized["Item_rating_reply"] = rating["ItemRatingReply"]
    return normalized
