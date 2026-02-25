from db.async_db_operations import get_all_category_orm


async def get_all_categories_text():
    all_categories = await get_all_category_orm()

    return all_categories

async def main():

    import asyncio
    categories = await get_all_categories_text()
    import pdb;pdb.set_trace()
    print(categories)



if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
    
