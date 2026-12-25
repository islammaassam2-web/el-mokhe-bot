"campaign",
            campaign_command
        )
    )

    application.add_handler(
        ChatMemberHandler(
            growth_chat_member,
            ChatMemberHandler.CHAT_MEMBER
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            review_callback
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            edit_message
        )
    )

    logger.info(
        "El Mokhe AI Bot is running"
    )

    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":

    main()
