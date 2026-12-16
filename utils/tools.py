import hashlib

def hash_password(password):
    """密码哈希"""
    print(password.encode())
    return hashlib.sha256(password.encode()).hexdigest()



# 


if __name__ == '__main__':
    z = "Secu@7766"
    print(hash_password(z))


# INSERT INTO users VALUES(2,'wangyulong','4df926185639e46e8700971c7a2272354373fbd32253465d0eeab22e9fe86acd',0,'2025-06-06 08:20:23','2025-06-19 16:24:53.776539')