# list：有序，可改
users = ["admin", "ry", "test"]
users.append("new")        # 能加
print(users[0])            # admin

# tuple：有序，不可改
point = (3, 5)
print(point[0])            # 3
# point[0] = 9             # 报错 TypeError，改不了

# dict：键值对
user = {"id": 1, "name": "admin"}
print(user["name"])        # admin
print(user.get("age"))     # None，键不存在不报错

# set：去重
ids = {1, 2, 2, 3}
print(ids)                 # {1, 2, 3}，自动去重

"""
写法,	结构,	Java 对应,	        有序,	    可变,	        元素唯一,
[],	    list,	ArrayList<Object>,	✅,	    ✅,	        ❌,
(),	    tuple,	List.of(...),	    ✅,	    ❌ 元素不可换,	❌,
{},	    dict,	LinkedHashMap,	    ✅ 插入序,	✅,	        键唯一,
{1,2},	set,	HashSet,	        ❌,	    ✅,	        ✅,
"""