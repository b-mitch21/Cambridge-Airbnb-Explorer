"""CS 230-Final
Cambridge Airbnb investor explorer
Names: Ben Mitchell, Christian Pacheco, Evan Byra, Cole Brown, Alejandro Bravo
Section: 3
Dataset: Airbnb_camb_listings.csv
URL: https://cambridge-airbnb-explorer-baiufayqo8juseex3tpkah-cs230.streamlit.app/
This app helps first time investors decide which neighborhood and room type to buy in Cambridge. It estimates Airbnb revenue, nightly prices and competition by neighborhood from real listing data.
LLM Used: Claude
References: Pandas, matplotlib, streamlit, pydeck
"""

import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st
import pydeck as pdk

#[DEPLOY] Identify and explain
#To publish on the streamlit cloud we had to do it through GitHub, as well as make a txt file to go with that lists all the packages needed.
#Here we use just the file name so it can run anywhere instead of just locally from this device.
#Example: When the app starts, it goes to the airbnb_camb_listings.csv loads it and the hompage will show the number of active listings.
Data_file = 'airbnb_camb_listings.csv'

#Review rate was held constant at .5 because even though our dataset doesn't track this we just looked it up online,
#and saw that 50-70% of guests leave reviews. We chose to stick to the lower side of this metric.
review_rate = .5
#We assumed each stay was at least three nights even if some places allow just one night.
min_stay = 3
#We capped occupancy at .7 because realistically we don't see these being rented out more than 70% of a year.
max_occupancy = .7
#A median from only 1 or 2 listings isn't enough to make a strong assumption. We decided to make this variable constant at 5. 
min_listings_for_median = 5

#Streamlit reruns the entire script with every click. Caching it means it only runs once, therefore it works quicker.
@st.cache_data
def load_data(path = Data_file):
    df = pd.read_csv(path)
    #This column adds nothing because it is empty for Cambridge.
    df=df.drop(columns=['neighbourhood_group'])
    #Our investor is buying a property, and not a hotel, so hotels aren't included.
    df=df[df['room_type'] != 'Hotel room']
    #We can't estimate revenue without a price.
    df=df.dropna(subset=['price'])
    #This drops inactive listings from the past 12 months because those show no meaningful track record. 
    df=df[df['number_of_reviews_ltm']>0]
    #No reviews per month equates to zero, so we fill instead of dropping the row.
    df['reviews_per_month'] = df['reviews_per_month'].fillna(0)
    #We chose it to be at least 3 nights, or the listings minimum if it is longer, therefore a 30 night listing counts as 30.
    stay_length = df['minimum_nights'].fillna(min_stay).clip(lower=min_stay)
    #Divide reviews by the review rate to get the number of bookings.
    bookings = df['number_of_reviews_ltm']/review_rate
    #Booking times stay length gives nights, capped at 70% of the year.
    booked_nights = (bookings * stay_length).clip(upper=365 * max_occupancy)
    #Nightly times nights booked gives estimated yearly revenue. 
    #Revenue estimate: reviews -> bookings -> nights booked -> $ 
    df['est_booking_nights'] = booked_nights.round()
    df['est_annual_revenue'] = (df['price'] * df['est_booking_nights']).round()

    return df

#The home page explains the apps intended purpose, and is upfront that revenue is an estimate. 
def page_home(df):
    st.title('Cambridge Airbnb Investor Explorer')
    st.write('This app is designed to help investors explore the Cambridge Airbnb market. It helps investors decide on a neighborhood, room type, and how much competition to expect.')
    st.write(f'After cleaning the data, there are **{len(df):,} active listings** in Cambridge.')
    st.info(f'Revenue is an **estimate**: price * estimated booked nights. '
            f'It assumes {review_rate:.0%} of guests leave a review, each stay is at least '
            f'{min_stay} nights, and occupancy is capped at {max_occupancy:.0%}. '
            'Only listings reviewed in the past 12 months are included, so a brand-new listing may take time to earn this much.')

#Q1: shows revenue for that neighborhood depending on the room type selected.
def page_question1(df):
    st.header('Which neighborhoods earn the most for a room type?')
    room_type=st.selectbox('Room type', sorted(df['room_type'].unique()))
    #All neighborhoods start selected so the first view shows the entire city
    all_hoods=sorted(df['neighbourhood'].unique())
    hoods=st.multiselect('Neighborhoods', all_hoods, default=all_hoods)
    #If the user clears all the neighborhoods. It will show a message instead of an empty chart.
    if not hoods:
        st.warning('Choose at least one neighborhood to see results.')
        return
    filtered=df[(df['room_type']==room_type)&(df['neighbourhood'].isin(hoods))]
    if filtered.empty:
        st.warning(f'No active {room_type} listings in the selected neighborhoods.')
        return
    #We used medians because the mean had some outliers that brought the average up and didn't paint a clear picture of the neighborhood.
    summary=(
        filtered.groupby('neighbourhood')['est_annual_revenue']
        .agg(['median','count'])
        .sort_values('median', ascending=False)
    )
    #Drops a neighborhood with too few listings, but notify the user so they are aware. 
    too_few=summary[summary['count']<min_listings_for_median]
    summary=summary[summary['count']>=min_listings_for_median]
    if not too_few.empty:
        st.caption(f'Left out (fewer than {min_listings_for_median} listings): {", ".join(too_few.index)}')
    if summary.empty:
        st.warning('None of the selected neighborhoods have enough listings to compare.')
        return
    fig,ax=plt.subplots(figsize=(10,5))
    bars=ax.bar(summary.index,summary['median'],color='lightblue',edgecolor='black')
    ax.set_title(f'Median Estimated Annual Revenue - {room_type}')
    ax.set_xlabel('Neighborhood')
    ax.set_ylabel('Median estimated revenue ($ per year)')
    ax.yaxis.set_major_formatter(lambda y, _: f'${y:,.0f}')
    #The n= label represent the amount of competition in that area, as well as representing how reliable the median is.
    #[LIST_COMP] Identify & EXPLAIN:
    #Claude wrote this to make the labels on top of each bar in the Q1 chart. It loops through the listing count for each neighborhood and turns each number into a label that starts with n=.
    #Example: counts [12,7] become ["n=12", "n=7"]
    ax.bar_label(bars,labels=[f'n={n}' for n in summary['count']],fontsize=8)
    plt.xticks(rotation=45, ha='right')
    fig.tight_layout()
    st.pyplot(fig)

    top=summary.index[0]
    st.write(f'**{top}** has the highest median estimate for {room_type.lower()} listings: '
                f'about **${summary["median"].iloc[0]:,.0f} per year**.')
    st.caption('n=number of listings behind each bar. Fewer listings will result in a less reliable median, and the count will also show how much competition you would face.')

#Gives each map dot a color, the last number in each list is transparency so overlapping dots can still be seen.
#[AI_REWRITE] Revise
#The AI originally gave a version that was hard to read with the list of numbers given in the def revenue_color section and it was honestly hard to understand.
#Our solution returns the same results but in an easier and more readable way. Instead of trying to interpret what each one means there we have a section that 
#directly connects the dictionary to the color. 
REVENUE_COLORS={
    'red': [230,57,70,180],
    'orange': [244,162,97,180],
    'green': [42,157,143,180],

}

def revenue_color(revenue, low_cut, high_cut):
    #Bottom third of revenue = red
    if revenue < low_cut:
        return REVENUE_COLORS['red']
    #Middle third = orange
    elif revenue < high_cut:
        return REVENUE_COLORS['orange']
    #Top third = green
    else:
        return REVENUE_COLORS['green']

#Q2: Map of listings in users price range that has a proven track record of rentals.
def page_question2(df):
    st.header('Where are listings in my price range with a proven track record?')
    #Slider defaults to $500 instead of the max, because a few very expensive listings would stretch it and hide most the realistic market.
    min_price = int(df['price'].min())
    max_price = int(df['price'].max())
    price_range = st.slider('Price range ($)', min_price, max_price, (min_price, 500))
    #This label says "12 months" because the filter uses number_of_reviews_ltm
    min_reviews = st.number_input('Minimum reviews in past 12 months', min_value=0,value=5,step=1)
    filtered=df[(df['price']>=price_range[0]) &
            (df['price']<=price_range[1]) & 
            (df['number_of_reviews_ltm']>=min_reviews)].copy()
    if filtered.empty:
        st.warning('No listings match your criteria, try a wider price range or fewer reviews.')
        return
    #Color cutoffs split all into three categories. That way the colors will always mean the same thing no matter what the filter is.
    low_cut=df['est_annual_revenue'].quantile(1/3)
    high_cut=df['est_annual_revenue'].quantile(2/3)
    filtered['color']=filtered['est_annual_revenue'].apply(lambda r: revenue_color(r,low_cut,high_cut))
    filtered['price_label']=filtered['price'].map(lambda p:f'${p:,.0f}')
    filtered['revenue_label']=filtered['est_annual_revenue'].map(lambda r:f'${r:,.0f}')

    #One dot per listing. The min and max pixel sizes keep the dots visible when zoomed out, but also makes sure they don't get too big when zoomed in.
    layer=pdk.Layer(
        'ScatterplotLayer',
        data=filtered,
        get_position='[longitude, latitude]',
        get_color='color',
        get_radius=40,
        radius_min_pixels=3,
        radius_max_pixels=10,
        pickable=True
    )
    #Centers the map around the listings that match the filters.
    view=pdk.ViewState(latitude=filtered['latitude'].mean(),
                       longitude=filtered['longitude'].mean(), zoom=12, pitch=0)
    #Hovering over a dot shows neighborhood, room type, price, and revenue.
    tooltip={'html':'<b>{name}:</b><br/>{neighbourhood} {room_type}<br/>{price_label} per night<br/>Estimated annual revenue: {revenue_label} per year'}
    st.pydeck_chart(pdk.Deck(layers=[layer],initial_view_state=view,tooltip=tooltip))
    st.write(f'**{len(filtered)} listings** match.')
    st.markdown(f'**Colors:** red = low revenue (under ${low_cut:,.0f}), '
                f'orange = medium, green = high (over ${high_cut:,.0f})')
    st.caption('Revenue bands split all active listings into thirds. Using estimates only.')

#Q3: How does nightly price compare across neighborhoods? So the investor knows what to charge.
def page_question3(df):
    st.header('How does nightly price compare across neighborhoods?')
    #A separate key keeps this choice independent of that in Q1.
    room_type=st.selectbox('Room type', sorted(df['room_type'].unique()),key='q3_room')
    #Lets the user leave out the monthly rentals, which would charge lower nightly prices and drag medians down.
    max_nights=st.slider('Maximum minimum stay (nights)',1,90,30)
    filtered=df[(df['room_type']==room_type)&
                (df['minimum_nights']<=max_nights)]
    if filtered.empty:
        st.warning('No matching listings, try a longer minimum stay.')
        return
    #Median price per neighborhood, using the same 5-listing minimum as Q1. Sorted low to high to so the most expensive neighborhood ends up at the top of the chart.
    summary=(
        filtered.groupby('neighbourhood')['price']
        .agg(['median','count'])
        .sort_values('median',ascending=True)
    )
    summary=summary[summary['count']>= min_listings_for_median]

    if summary.empty:
        st.warning('No neighborhood has enough listings to compare with these parameters')
        return
    #[MANUAL_CALC] Identify and explain
    #AI wrote this to show a max value found by hand with this loop. It starts with highest price and hood being 0 and an empty string so that they are able to be adjusted as the loop progresses.
    #It will assign a price value and a neighborhood until a higher one comes along. 
    #It will then compare with pandas .max() and will show a caption if they match or a warning if they don't.
    #Example: highest_price 0 / highest_hood '' will become 185/'Cambridgeport' then 240/'Mid-Cambridge'.
    highest_price = 0
    highest_hood = ''
    for hood, price in summary['median'].items():
        if price > highest_price:
            highest_price = price
            highest_hood = hood
    pandas_max = summary['median'].max()
    if highest_price == pandas_max:
        st.caption(f'Check: our loop found {highest_hood} at ${highest_price:,.0f}, '
                    f'which matches pandas .max() (${pandas_max:,.0f}).')
    else:
        st.warning('Loop result and pandas result do not match')
    #Horizontal bars making it easier for neighborhood names to be read.
    fig,ax=plt.subplots(figsize=(10,6))
    bars=ax.barh(summary.index,summary['median'],color='purple')
    ax.set_title(f'Median nightly price - {room_type} (min stay up to {max_nights})')
    ax.set_xlabel('Median nightly price ($)')
    ax.set_ylabel('Neighborhood')
    #Gave it an extra 20% of space on the right so that price labels fit past the longest bar.
    ax.set_xlim(0,summary['median'].max()*1.2)
    ax.xaxis.set_major_formatter(lambda x, _:f'${x:,.0f}')
    ax.bar_label(bars,labels=[f'${m:,.0f} (n={n})' for m, n in zip(summary["median"],summary['count'])],
                 fontsize=8)
    fig.tight_layout()
    st.pyplot(fig)
    st.write(f'Highest: **{summary.index[-1]}** at about **${summary["median"].iloc[-1]:,.0f}** per night. '
             f'Lowest: **{summary.index[0]}** at about **${summary["median"].iloc[0]:,.0f}** per night')
    st.caption('Listings that require a 30+ night minimum are often monthly rentals. Lower the slider to compare true short term rentals')
    st.caption('Prices drop on longer lasting stays because hosts will discount nightly rates for the guaranteed occupancy with fewer cleanings.')



#Loads the data only once, then shows the pages in the sidebar. A dictionary of pages makes adding a new page a simple one-line change.    
def main():
    st.set_page_config(page_title='Cambridge Airbnb Investor Explorer', layout='wide')
    #[INPUT_CHECK] Augment
    #The AI wanted 'if' statements that show a warning when nothing fit the filter. We added a small try and except here so that if the CSV file is still missing,
    #the app will show a clear message instead of crashing with a long error.
    try:
        df=load_data()
    except FileNotFoundError:
        st.error(f'Could not find {Data_file}. Make sure the CSV file is in the same folder as the app.')
        st.stop()
    #[DICT_DRIVEN] Identify and explain
    #AI wrote this dictionary to run the sidebar navigation, with each key being the label shown in the sidebar.
    #Each value is the function that draws that page.
    #Example: clicking the "Q2: Map of listings" runs page_question2(df)
    pages={
        'Home': page_home,
        'Q1: Revenue by neighborhood': page_question1,
        'Q2: Map of listings': page_question2,
        'Q3: Price by neighborhood': page_question3,
    }
    choice=st.sidebar.radio('Go to', list(pages.keys()))
    pages[choice](df) 


main()        