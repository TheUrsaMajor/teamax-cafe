import json
M='''Chai|#FF914D|chai
Kadak Chai|12|v|Strong, slow-boiled milk tea with a proper kick
Elaichi Chai|15|v|Milk tea scented with crushed green cardamom
Green Tea|15|v|Light, clean and served without milk
Masala Chai|20|v|Milk tea simmered with warming whole spices
Lemon Tea|20|v|Tangy black tea with a squeeze of lemon
Paan Chai|25|v|Milk tea with the sweet, minty flavour of paan
Rose Chai|25|v|Milk tea with a gentle floral rose note
Kulhad Chai|25|v|Hot milk tea served in an earthy clay cup|chai
Hot Coffee|#4A2A1C|coffee
Max Cappuccino|39|v|Our house cappuccino under a thick cap of foam|coffee
Chocolate Coffee|59|v|Hot coffee rounded out with rich chocolate
Almond Coffee|89|v|Creamy hot coffee with a nutty almond finish
Cold Coffee|#8C7462|coldcoffee
Cold Coffee|79|v|Chilled, creamy and blended till frothy|coldcoffee
Cold Coffee with Oreo|99|v|Our cold coffee blended with crushed Oreo
Cold Coffee with Ice Cream|99|v|Cold coffee finished with a scoop of ice cream
Milkshakes|#0CC9B4|milkshake
Vanilla Milkshake|79|v|Cool, classic and creamy
Mango Milkshake|79|v|Sweet mango blended with chilled milk
Strawberry Milkshake|79|v|Pink, fruity and lightly tangy
Butterscotch Milkshake|79|v|Buttery caramel flavour in chilled milk
Badam Milkshake|89|v|Chilled milk with rich almond flavour
Chocolate Milkshake|89|v|Smooth, cold and very chocolatey
Caramel Milkshake|89|v|Golden caramel swirled through cold milk
Dates Milkshake|99|v|Naturally sweet dates blended with milk
Pista Milkshake|99|v|Nutty pistachio flavour in chilled milk
Chocolate & Oreo Milkshake|99|v|Chocolate shake with crushed Oreo
KitKat Milkshake|99|v|Chocolate shake with crunchy KitKat bits
Dry Fruit Milkshake|99|v|Creamy shake loaded with dry fruits
Mojitos|#8CC63F|
Virgin Mojito|59|v|Mint, lime and fizz over ice
Blue Curacao|59|v|Bright blue citrus cooler, non-alcoholic
Lassi|#0CC9B4|
Salty Lassi|59|v|Chilled churned curd with a pinch of salt
Sweet Lassi|59|v|Thick, sweet and cooling
Mango Lassi|59|v|Churned curd with sweet mango
Chocolate Lassi|79|v|Creamy lassi with a chocolate twist
Dry Fruit Lassi|89|v|Rich lassi topped with dry fruits
Thickshakes|#6E9C14|thickshake
Vanilla Thickshake|129|v|Extra thick and spoon-worthy
Butterscotch Thickshake|139|v|Thick and creamy with buttery caramel flavour
Chocolate Thickshake|139|v|Dense, dark and deeply chocolatey|thickshake
Strawberry Thickshake|139|v|Thick, fruity and pink
Caramel Thickshake|149|v|Thick shake with ribbons of caramel
KitKat Thickshake|149|v|Thick chocolate shake with KitKat crunch
Chocolate & Oreo Thickshake|149|v|Thick chocolate shake with crushed Oreo
French Fries|#0CC9B4|fries
Classic Fries|59|v|Golden, crisp and lightly salted
Pepper Fries|59|v|Crisp fries tossed with black pepper
Masala Fries|59|v|Crisp fries dusted with desi masala
Peri Peri Fries|69|v|Crisp fries in tangy, spicy peri peri|fries
Peri Peri Loaded Fries|89|v|Peri peri fries piled with toppings
Cheese Loaded Fries|99|v|Hot fries smothered in cheese
Burgers|#E1261C|burger
Classic Burger|79,89,89|b|Crisp patty, fresh veggies and creamy sauce|burger
Tandoori Burger|89,99,109|b|Smoky tandoori sauce over a crisp patty
BBQ Burger|89,99,109|b|Sweet and smoky barbecue sauce
Mint Burger|89,99,109|b|Fresh, zingy mint sauce
Peri Peri Burger|109,109,129|b|Our spicy one, with fiery peri peri sauce
Sandwiches|#D95B13|sandwich
Max Grill Sandwich|69,79,89|b|Our house sandwich, grilled till golden|sandwich
Tandoori Sandwich|69,79,89|b|Grilled with a smoky tandoori filling
Peri Peri Sandwich|79,89,99|b|Grilled with a spicy peri peri filling
Cheese Corn Bites|79|v|Sweet corn and melted cheese in every bite
Vada Pav|#0CC9B4|vadapav
Classic Vada Pav|39|v|Spiced potato vada in a soft pav|vadapav
Max Vada Pav|49|v|Our house version of the Mumbai classic
Videsi Vada Pav|49|v|The desi favourite with a western twist
Peri Peri Vada Pav|49|v|Vada pav with a peri peri kick
Maggi|#FFC500|maggi
Masala Maggi|49|v|The one you grew up with, hot and slurpy|maggi
Cheesy Maggi|59|v|Masala Maggi with melted cheese
Peri Peri Maggi|69|v|Maggi tossed in spicy peri peri
Butter Masala Maggi|69|v|Buttery, spicy and extra rich
Egg Maggi|79|e|Masala Maggi with egg
Snacks|#FF914D|nuggets
Peri Peri Potato Wedges|69|v|Chunky wedges in peri peri spice
Chilli Garlic Potato Bites|79|v|Crisp potato bites with chilli and garlic
Cheesy Garlic Bread|79|v|Toasted garlic bread under melted cheese|toast
Crispy Veg Fingers|79|v|Crunchy crumbed veggie fingers
Nuggets|89|n|Golden, crunchy chicken bites with dip|nuggets
Cheese Corn Nuggets|89|v|Crunchy outside, cheesy corn inside
Veg Spring Rolls|89|v|Crisp rolls packed with veggies|rolls
Chicken Spring Rolls|109|n|Crisp rolls with a savoury chicken filling
Paneer Fingers|109|v|Crumb-fried paneer sticks
Paneer Popcorn|119|v|Bite-size crispy paneer
Crispy Chicken Popcorn|129|n|Bite-size crunchy chicken
Crispy Chicken Strips|129|n|Tender chicken strips in a crunchy coat
Shakes|#FFC500|shakes
Banana PB Shake|99|v|Banana and peanut butter, thick and filling
Oats Banana Shake|109|v|Oats and banana, a breakfast in a glass
Coffee Banana Shake|109|v|Banana with a shot of coffee energy
Chocolate PB Shake|119|v|Chocolate and peanut butter together
Dates & Banana Shake|119|v|Sweetness from dates and ripe banana
Salads|#2A8C00|salad
Classic Garden Salad|69|v|Crisp, fresh seasonal vegetables
Sweet Corn Salad|89|v|Juicy sweet corn with fresh veggies
Sprouts Salad|89|v|Crunchy sprouts with a tangy dressing
Chickpea Salad|99|v|Hearty chickpeas with chopped veggies
Protein Egg Salad|109|e|Fresh veggies with boiled egg
Corn & Paneer Salad|119|v|Sweet corn and soft paneer cubes
Paneer Tikka Salad|139|v|Smoky paneer tikka over fresh greens
Grilled Chicken Salad|159|n|Grilled chicken over crisp greens|salad
Momos|#D95B13|momos
Veg Steamed Momos|69|v|Soft steamed dumplings with veg filling
Veg Fried Momos|79|v|Crisp fried dumplings with veg filling
Paneer Momos|89|v|Dumplings stuffed with spiced paneer
Chicken Steamed Momos|89|n|Juicy chicken in soft steamed wraps
Chicken Fried Momos|99|n|Juicy chicken, fried till crisp
Healthy Bowls|#62CBB0|bowl
Sprouts & Corn Bowl|89|v|Sprouts and sweet corn, light and crunchy
Overnight Oats Bowl|89|v|Creamy oats, soaked overnight and served cold
Fruit & Yogurt Bowl|99|v|Fresh fruit over chilled yogurt
Classic Veg Rice Bowl|99|v|Rice topped with seasoned vegetables
Rajma Rice Bowl|109|v|Homestyle rajma over steamed rice
Chickpea Power Bowl|119|v|Chickpeas and veggies to keep you going|bowl2
Egg Protein Bowl|119|e|Eggs with veggies, high on protein
PB Banana Oats Bowl|119|v|Oats with banana and peanut butter
Paneer Protein Bowl|149|v|Paneer and veggies, high on protein
Paneer Tikka Bowl|159|v|Smoky paneer tikka in a hearty bowl
Grilled Chicken Bowl|169|n|Grilled chicken with wholesome sides
Chicken Tikka Bowl|179|n|Smoky chicken tikka in a hearty bowl
Eggs & Omelettes|#8CC63F|omelette
Boiled Eggs (2)|39|e|Two boiled eggs, simple and filling
Masala Boiled Eggs|49|e|Boiled eggs tossed in masala
Masala Omelette|59|e|Fluffy omelette with onion and spice|omelette
Cheese Omelette|69|e|Fluffy omelette with melted cheese
Toast|#0047AB|toast
Peanut Butter Toast|59|v|Crisp toast with creamy peanut butter
Egg Bhurji Toast|69|e|Spiced scrambled egg on toast
Banana PB Toast|79|v|Peanut butter toast with sliced banana
Chilli Cheese Toast|79|v|Melted cheese with a chilli kick|toast
Paneer Bhurji Toast|89|v|Spiced crumbled paneer on toast
Smoothies|#3B9B9B|smoothie
Banana Smoothie|89|v|Smooth, simple and naturally sweet
Mango Smoothie|99|v|Thick blend of sweet mango
Mixed Fruit Smoothie|109|v|A bit of everything fruity|smoothie
Chocolate Banana Smoothie|109|v|Ripe banana with chocolate
Mango Oats Smoothie|109|v|Mango and oats, filling and fruity
Strawberry Smoothie|109|v|Bright and berry sweet
PB Banana Smoothie|119|v|Peanut butter and banana, extra creamy
Blueberry Smoothie|129|v|Blueberries in a cool, thick blend'''
q=lambda s:"'"+s.replace("'","''")+"'"
D={'v':"'veg'",'e':"'egg'",'n':"'nonveg'",'':'null','b':'null'}
out=[];c=0;n=0;s=0
for l in M.split('\n'):
    p=l.split('|')
    if p[1].startswith('#'):
        c+=1;s=0
        out.append(f"insert into public.categories(name,sort,color,image_url) values({q(p[0])},{c},'{p[1]}',{q('img/'+p[2]+'.webp') if p[2] else 'null'});");cat=p[0];continue
    s+=1;n+=1;pr=p[1].split(',')
    v=json.dumps([{'n':a,'p':int(b),'t':t} for a,b,t in zip(['Veg','Paneer','Chicken'],pr,['veg','veg','nonveg'])]) if len(pr)>1 else '[]'
    img=q('img/'+p[4]+'.webp') if len(p)>4 else 'null'
    out.append(f"insert into public.items(category_id,name,description,price,diet,variants,image_url,sort) select id,{q(p[0])},{q(p[3])},{pr[0]},{D[p[2]]},'{v}',{img},{s} from public.categories where name={q(cat)};")
import sys
S={"name":"TeaMax Cafe","phone":"7585888694","instagram":"teamaxcafedgp","facebook":"","whatsapp":"7585888694","zomato":"","swiggy":"","review_url":"https://search.google.com/local/writereview?placeid=ChIJs9ghbYxx9zkReDlMd8StocE","maps_url":"https://www.google.com/maps/place/?q=place_id:ChIJs9ghbYxx9zkReDlMd8StocE","upi_id":"","upi_name":"TeaMax Cafe","open":"11:00","close":"23:00","enforce_hours":"true","lat":"23.5315131","lng":"87.3463707","radius":"150","geo_on":"true","paused":False,"announcement":"","tax_pct":"0","tax_label":"GST"}
out.append(f"insert into public.settings(id,data) values(1,{q(json.dumps(S))}) on conflict(id) do update set data=excluded.data;")
for i in range(1,7): out.append(f"insert into public.tables(label,sort) values('Table {i}',{i});")
open('db/02_seed.sql','w').write('\n'.join(out));print(n,c)
